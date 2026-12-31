pub mod ffi;
mod resample;

use std::path::{Path, PathBuf};
use std::sync::mpsc::{channel, Receiver, RecvTimeoutError, Sender, TryRecvError};
use std::time::Duration;

use serde_json::{json, Value};
use tinyasr::{lid, Event, Models, Session, Transcription, Word, DEFAULT_BEAM};

use resample::Resampler;

const SR: usize = 16_000;
// tinyasr drops words when a recording opens mid-speech: it needs silence before the first one.
const LEAD: usize = SR / 2;
const SURE: f32 = 0.8;
const LIKELY: f32 = 0.5;
const LANGUAGES: [&str; 4] = ["en", "es", "it", "pt"];
const MODEL: &str = "en-es-it-pt.tzf";
const DETECTOR: &str = "tinylid.bin";
const VOICE: &str = "silero_vad.onnx";
const REMEMBERED: &str = "language";
const CHECKS: [usize; 5] = [2 * SR, 3 * SR, 5 * SR, 10 * SR, 20 * SR];
const FILE_SPEECH: usize = 20 * SR;
const FILE_WAIT: usize = 300 * SR;

enum Cmd {
    Audio(Vec<f32>),
    Finish,
}

pub struct Options {
    pub models: PathBuf,
    pub state: Option<PathBuf>,
    pub language: String,
    pub locale: String,
    pub rate: u32,
    pub live: bool,
}

pub struct Dictation {
    tx: Sender<Cmd>,
    rx: Receiver<Value>,
}

impl Dictation {
    pub fn start(o: Options) -> Result<Dictation, String> {
        let fixed = !o.language.is_empty();
        let language = if fixed {
            supported(&o.language).ok_or_else(|| unsupported(&o.language))?
        } else {
            starting_language(o.state.as_deref(), &o.locale)
        };
        if !(8_000..=192_000).contains(&o.rate) {
            return Err(format!("unsupported sample rate: {}", o.rate));
        }
        let (tx, commands) = channel();
        let (events, rx) = channel();
        let failed = events.clone();
        std::thread::Builder::new()
            .name("alpi-speech".into())
            .spawn(move || {
                let run = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
                    Worker { models: o.models, state: o.state, language, fixed, live: o.live, resampler: Resampler::new(o.rate), commands, events, audio: vec![0.0; LEAD], finished: false }.run()
                }));
                let error = match run {
                    Ok(Ok(())) | Ok(Err(Stop::Gone)) => return,
                    Ok(Err(Stop::Failed(e))) => e,
                    Err(_) => "the speech engine stopped unexpectedly".to_string(),
                };
                let _ = failed.send(json!({ "type": "error", "detail": error }));
            })
            .map_err(|e| format!("cannot start the speech engine: {e}"))?;
        Ok(Dictation { tx, rx })
    }

    pub fn push(&self, samples: Vec<f32>) {
        let _ = self.tx.send(Cmd::Audio(samples));
    }

    pub fn finish(&self) {
        let _ = self.tx.send(Cmd::Finish);
    }

    pub fn next(&self, wait: Duration) -> Option<Value> {
        match self.rx.recv_timeout(wait) {
            Ok(v) => Some(v),
            Err(RecvTimeoutError::Timeout) => None,
            Err(RecvTimeoutError::Disconnected) => Some(json!({ "type": "end" })),
        }
    }
}

enum Stop {
    Gone,
    Failed(String),
}

impl From<String> for Stop {
    fn from(e: String) -> Stop {
        Stop::Failed(e)
    }
}

struct Worker {
    models: PathBuf,
    state: Option<PathBuf>,
    language: &'static str,
    fixed: bool,
    live: bool,
    resampler: Resampler,
    commands: Receiver<Cmd>,
    events: Sender<Value>,
    audio: Vec<f32>,
    finished: bool,
}

fn threads() -> usize {
    std::thread::available_parallelism().map_or(1, |n| (n.get() / 2).clamp(1, 4))
}

fn supported(code: &str) -> Option<&'static str> {
    let base = code.trim().split(['-', '_']).next().unwrap_or("").to_ascii_lowercase();
    LANGUAGES.into_iter().find(|l| *l == base)
}

fn starting_language(state: Option<&Path>, locale: &str) -> &'static str {
    state.and_then(|d| std::fs::read_to_string(d.join(REMEMBERED)).ok()).and_then(|s| supported(&s)).or_else(|| supported(locale)).unwrap_or("en")
}

fn load_models(dir: &Path) -> Result<Models, String> {
    let mut m = Models::load_file(dir.join(MODEL), dir.join(VOICE)).map_err(|e| format!("cannot load the speech model: {e}"))?;
    m.set_threads(threads());
    Ok(m)
}

fn load_detector(dir: &Path) -> Result<lid::Model, String> {
    let mut d = lid::Model::from_file(dir.join(DETECTOR)).map_err(|e| format!("cannot load the language detector: {e}"))?;
    let vad = std::fs::read(dir.join(VOICE)).map_err(|e| format!("cannot load the voice detector: {e}"))?;
    d.set_vad(&vad).map_err(|e| format!("cannot load the voice detector: {e}"))?;
    d.set_threads(threads());
    Ok(d)
}

fn write_words(out: &mut String, words: &[Word]) {
    for w in words {
        if !out.is_empty() && !w.join {
            out.push(' ');
        }
        out.push_str(&w.text);
    }
}

#[derive(Default)]
struct Live {
    said: String,
    open: String,
}

impl Live {
    fn shown(&self) -> String {
        format!("{} {}", self.said.trim(), self.open.trim()).trim().to_string()
    }

    fn take(&mut self, events: Vec<Event>) -> bool {
        let mut changed = false;
        for e in events {
            match e {
                Event::Commit(w) => {
                    write_words(&mut self.said, &w);
                    self.open.clear();
                }
                Event::Replace(w) => {
                    self.said.clear();
                    write_words(&mut self.said, &w);
                    self.open.clear();
                }
                Event::Partial { open, tail } => {
                    self.open.clear();
                    write_words(&mut self.open, &open);
                    write_words(&mut self.open, &tail);
                }
                Event::Eou { .. } => continue,
            }
            changed = true;
        }
        changed
    }
}

impl Worker {
    fn emit(&self, v: Value) -> Result<(), Stop> {
        self.events.send(v).map_err(|_| Stop::Gone)
    }

    fn recv(&mut self) -> Result<Cmd, Stop> {
        self.commands.recv().map_err(|_| Stop::Gone)
    }

    // Everything already queued, so a slow device decodes its backlog once instead of piece by piece.
    fn hear(&mut self, first: Vec<f32>) -> Result<(), Stop> {
        let mut next = Some(first);
        loop {
            if let Some(x) = next.take() {
                let x = self.resampler.push(&x);
                self.audio.extend(x);
            }
            match self.commands.try_recv() {
                Ok(Cmd::Audio(x)) => next = Some(x),
                Ok(Cmd::Finish) => {
                    self.finished = true;
                    return Ok(());
                }
                Err(TryRecvError::Empty) => return Ok(()),
                Err(TryRecvError::Disconnected) => return Err(Stop::Gone),
            }
        }
    }

    fn wait(&mut self) -> Result<(), Stop> {
        match self.recv()? {
            Cmd::Audio(x) => self.hear(x),
            Cmd::Finish => {
                self.finished = true;
                Ok(())
            }
        }
    }

    fn run(mut self) -> Result<(), Stop> {
        if self.live { self.run_live() } else { self.run_file() }
    }

    fn done(&self, text: &str, language: &str) -> Result<(), Stop> {
        self.emit(json!({ "type": "done", "text": text.trim(), "language": language }))
    }

    fn heard(&self, text: &str, language: &str, sure: bool) -> Result<(), Stop> {
        if let Some(d) = self.state.as_ref().filter(|_| sure && !self.fixed && !text.trim().is_empty()) {
            let _ = std::fs::write(d.join(REMEMBERED), language);
        }
        self.done(text, language)
    }

    fn run_live(&mut self) -> Result<(), Stop> {
        let detector = if self.fixed { None } else { Some(load_detector(&self.models)?) };
        let models = load_models(&self.models)?;
        let mut sure = self.fixed;
        let mut check = 0;
        let mut guess = None;
        let mut heard_at = 0;
        let mut shown = (String::new(), self.language);
        loop {
            let language = self.language;
            let mut session = Session::new(&models, language, Default::default())?;
            let mut live = Live::default();
            let mut fed = 0;
            while self.language == language {
                if fed < self.audio.len() {
                    let events = session.push(&self.audio[fed..]);
                    fed = self.audio.len();
                    if live.take(events) {
                        self.emit(json!({ "type": "text", "final": live.said, "open": live.open }))?;
                    }
                }
                if let Some(d) = detector.as_ref().filter(|_| !sure && check < CHECKS.len() && self.audio.len() >= heard_at + SR / 2) {
                    heard_at = self.audio.len();
                    let speech = d.speech(&self.audio).unwrap_or_default();
                    if speech.len() >= CHECKS[check] {
                        check += CHECKS[check..].iter().filter(|c| speech.len() >= **c).count();
                        // One sure guess can be wrong and a switch is final, so two in a row must agree.
                        let before = std::mem::replace(&mut guess, pick(d, &speech, SURE));
                        if let Some(l) = guess.filter(|_| guess == before) {
                            sure = true;
                            self.language = l;
                            continue;
                        }
                    }
                }
                if self.finished {
                    break;
                }
                self.wait()?;
            }
            if self.language != language && !self.finished {
                shown = (live.shown(), language);
                continue;
            }
            live.take(session.finish());
            if let Some(d) = detector.as_ref().filter(|_| !sure) {
                let speech = d.speech(&self.audio).unwrap_or_default();
                self.language = pick(d, &speech, last_bar(speech.len(), live.said.is_empty())).unwrap_or(language);
            }
            if self.language != language {
                let text = whole(&models, self.language, &self.audio)?;
                if !text.trim().is_empty() {
                    return self.heard(&text, self.language, sure);
                }
            }
            if !live.said.trim().is_empty() {
                return self.heard(&live.said, language, sure && self.language == language);
            }
            let (text, language) = nothing_said(shown, || detector.as_ref().and_then(|d| foreign(d, &d.speech(&self.audio).unwrap_or_default())))?;
            return self.heard(&text, language, false);
        }
    }

    fn run_file(&mut self) -> Result<(), Stop> {
        if !self.fixed {
            let detector = load_detector(&self.models)?;
            let mut heard_at = 0;
            let speech = loop {
                let enough = self.finished || self.audio.len() >= FILE_WAIT;
                if enough || self.audio.len() >= heard_at + 10 * SR {
                    heard_at = self.audio.len();
                    let speech = detector.speech(&self.audio).unwrap_or_default();
                    if enough || speech.len() >= FILE_SPEECH {
                        break speech;
                    }
                }
                self.wait()?;
            };
            if speech.is_empty() && self.finished {
                return self.done("", "");
            }
            if let Some(l) = foreign(&detector, &speech) {
                return Err(Stop::Failed(format!("{}; set the language to transcribe it anyway", unsupported(&l))));
            }
            self.language = pick(&detector, &speech, 0.0).unwrap_or(self.language);
        }
        let models = load_models(&self.models)?;
        let mut t = Transcription::new(&models, self.language, DEFAULT_BEAM)?;
        let mut text = String::new();
        loop {
            t.push(&std::mem::take(&mut self.audio));
            if self.finished {
                t.finish();
            }
            for words in &mut t {
                write_words(&mut text, &words);
                self.emit(json!({ "type": "progress", "seconds": words.last().map_or(0.0, |w| w.end) }))?;
            }
            if self.finished {
                return self.done(&text, self.language);
            }
            self.wait()?;
        }
    }
}

fn unsupported(language: &str) -> String {
    format!("speech in {language:?} is not supported, only in {}", LANGUAGES.join(", "))
}

// Asked only among its four languages, the detector always names one of them, whatever is spoken.
fn foreign(d: &lid::Model, speech: &[f32]) -> Option<String> {
    let (code, p) = d.detect(speech, &[])?;
    is_foreign(&code, p, speech.len()).then(|| code.to_string())
}

fn is_foreign(code: &str, p: f32, speech: usize) -> bool {
    speech >= CHECKS[0] && p >= SURE && supported(code).is_none()
}

// Words the user already saw outlive a language switch that found none.
fn nothing_said<'a>(shown: (String, &'a str), foreign: impl FnOnce() -> Option<String>) -> Result<(String, &'a str), Stop> {
    if !shown.0.is_empty() {
        return Ok(shown);
    }
    foreign().map_or(Ok(shown), |l| Err(Stop::Failed(unsupported(&l))))
}

fn pick(d: &lid::Model, speech: &[f32], bar: f32) -> Option<&'static str> {
    if speech.is_empty() {
        return None;
    }
    let (code, p) = d.detect(speech, &LANGUAGES)?;
    if p < bar { None } else { supported(&code) }
}

// How sure a finished dictation must be to be written again in another language: words already there need a better reason.
fn last_bar(speech: usize, nothing_said: bool) -> f32 {
    match (nothing_said, speech >= CHECKS[0]) {
        (true, _) => 0.0,
        (false, true) => LIKELY,
        (false, false) => SURE,
    }
}

fn whole(models: &Models, language: &str, audio: &[f32]) -> Result<String, String> {
    let mut t = Transcription::new(models, language, DEFAULT_BEAM)?;
    t.push(audio);
    t.finish();
    let mut text = String::new();
    for words in &mut t {
        write_words(&mut text, &words);
    }
    Ok(text)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn shipped() -> PathBuf {
        Path::new(env!("CARGO_MANIFEST_DIR")).join("../alpi/speech/models")
    }

    fn temp(name: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("alpi-speech-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    fn start(models: PathBuf, language: &str, live: bool) -> Result<Dictation, String> {
        Dictation::start(Options { models, state: None, language: language.into(), locale: "es-ES".into(), rate: 48_000, live })
    }

    fn last(d: &Dictation) -> Value {
        loop {
            let e = d.next(Duration::from_secs(60)).expect("the engine went quiet");
            if ["done", "error", "end"].contains(&e["type"].as_str().unwrap()) {
                return e;
            }
        }
    }

    #[test]
    fn silence_ends_with_no_words_in_both_modes() {
        for live in [true, false] {
            let d = start(shipped(), "", live).unwrap();
            for _ in 0..30 {
                d.push(vec![0.0; 4_800]);
            }
            d.finish();
            let e = last(&d);
            assert_eq!((e["type"].as_str(), e["text"].as_str()), (Some("done"), Some("")), "{e}");
        }
    }

    #[test]
    fn a_missing_model_is_an_error_not_a_hang() {
        let d = start(PathBuf::from("/nowhere"), "es", true).unwrap();
        assert!(last(&d)["detail"].as_str().unwrap().contains("cannot load the speech model"));
    }

    #[test]
    fn other_languages_and_rates_are_refused_before_anything_starts() {
        assert_eq!(start(shipped(), "fr", true).err().unwrap(), "speech in \"fr\" is not supported, only in en, es, it, pt");
        let o = Options { models: shipped(), state: None, language: String::new(), locale: String::new(), rate: 100, live: true };
        assert_eq!(Dictation::start(o).err().unwrap(), "unsupported sample rate: 100");
    }

    #[test]
    fn the_last_language_wins_over_the_locale_and_an_unknown_locale_is_english() {
        let d = temp("start");
        assert_eq!(starting_language(Some(&d), "pt_BR"), "pt");
        assert_eq!(starting_language(None, "fr-FR"), "en");
        std::fs::write(d.join(REMEMBERED), "es").unwrap();
        assert_eq!(starting_language(Some(&d), "pt_BR"), "es");
        std::fs::remove_dir_all(d).unwrap();
    }

    #[test]
    fn only_a_sure_dictation_with_words_is_remembered() {
        let d = temp("remember");
        let (_tx, commands) = channel();
        let (events, _rx) = channel();
        let w = Worker { models: PathBuf::new(), state: Some(d.clone()), language: "en", fixed: false, live: true, resampler: Resampler::new(16_000), commands, events, audio: Vec::new(), finished: false };
        assert!(w.heard("  ", "es", true).is_ok() && w.heard("hola", "es", false).is_ok());
        assert_eq!(starting_language(Some(&d), "it"), "it");
        assert!(w.heard("hola", "es", true).is_ok());
        assert_eq!(starting_language(Some(&d), "it"), "es");
        std::fs::remove_dir_all(d).unwrap();
    }

    #[test]
    fn only_a_sure_guess_over_enough_speech_is_foreign() {
        assert!(is_foreign("fr", SURE, 2 * SR));
        assert!(!is_foreign("fr", SURE - 0.01, 2 * SR));
        assert!(!is_foreign("fr", 1.0, 2 * SR - 1));
        assert!(!is_foreign("es", 1.0, 30 * SR));
    }

    #[test]
    fn a_dictation_without_words_keeps_what_was_shown_before_blaming_the_language() {
        let shown = Live { said: "hola".into(), open: " qué tal".into() }.shown();
        assert_eq!(shown, "hola qué tal");
        assert_eq!(nothing_said((shown, "es"), || Some("fr".into())).ok(), Some(("hola qué tal".into(), "es")));
        assert_eq!(nothing_said((String::new(), "es"), || None).ok(), Some((String::new(), "es")));
        assert!(matches!(nothing_said((String::new(), "es"), || Some("fr".into())), Err(Stop::Failed(e)) if e.contains("\"fr\" is not supported")));
    }

    #[test]
    fn words_already_heard_need_a_better_reason_to_be_replaced() {
        assert_eq!(last_bar(SR, true), 0.0);
        assert_eq!(last_bar(2 * SR, false), LIKELY);
        assert_eq!(last_bar(SR, false), SURE);
    }
}
