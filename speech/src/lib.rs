pub mod ffi;
pub mod manifest;
mod resample;
pub mod store;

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
const CHECKS: [usize; 5] = [2 * SR, 3 * SR, 5 * SR, 10 * SR, 20 * SR];
const FILE_SPEECH: usize = 20 * SR;
const FILE_WAIT: usize = 300 * SR;

enum Cmd {
    Audio(Vec<f32>),
    Finish,
    Retry,
}

pub struct Options {
    pub root: PathBuf,
    pub language: String,
    pub fixed: bool,
    pub rate: u32,
    pub live: bool,
}

pub struct Dictation {
    tx: Sender<Cmd>,
    rx: Receiver<Value>,
}

impl Dictation {
    pub fn start(o: Options) -> Result<Dictation, String> {
        let language = store::supported(&o.language).ok_or_else(|| format!("no speech model for language {:?}", o.language))?;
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
                    Worker { root: o.root, language, fixed: o.fixed, live: o.live, resampler: Resampler::new(o.rate), commands, events, audio: vec![0.0; LEAD], finished: false }.run()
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

    pub fn retry(&self) {
        let _ = self.tx.send(Cmd::Retry);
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
    root: PathBuf,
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

fn load_models(root: &Path, language: &str) -> Result<Models, String> {
    let model = store::model_for(language).ok_or("no speech model for this language")?;
    let dir = store::dir(root);
    let mut m = Models::load_file(dir.join(model.file.name), dir.join(manifest::VAD.name)).map_err(|e| format!("cannot load the speech model: {e}"))?;
    m.set_threads(threads());
    Ok(m)
}

fn load_detector(root: &Path) -> Result<lid::Model, String> {
    let dir = store::dir(root);
    let mut d = lid::Model::from_file(dir.join(manifest::LID.name)).map_err(|e| format!("cannot load the language detector: {e}"))?;
    let vad = std::fs::read(dir.join(manifest::VAD.name)).map_err(|e| format!("cannot load the voice detector: {e}"))?;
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
    fn hear(&mut self, first: Vec<f32>) -> Result<(usize, bool), Stop> {
        let from = self.audio.len();
        let mut retry = false;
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
                    break;
                }
                Ok(Cmd::Retry) => retry = true,
                Err(TryRecvError::Empty) => break,
                Err(TryRecvError::Disconnected) => return Err(Stop::Gone),
            }
        }
        Ok((from, retry))
    }

    fn has_model(&self, language: &str) -> bool {
        store::model_for(language).is_some_and(|m| store::installed(&self.root, &m.file))
    }

    fn need(&self, language: &str, blocking: bool) -> Result<(), Stop> {
        self.emit(json!({ "type": "need", "language": language, "blocking": blocking }))
    }

    // False when the host answers without the model: it could not get it, and the caller goes on without.
    fn wait_for(&mut self, language: &'static str) -> Result<bool, Stop> {
        if self.has_model(language) {
            return Ok(true);
        }
        self.need(language, true)?;
        loop {
            match self.recv()? {
                Cmd::Retry => return Ok(self.has_model(language)),
                Cmd::Audio(x) if !self.finished => {
                    let x = self.resampler.push(&x);
                    self.audio.extend(x);
                }
                Cmd::Finish => self.finished = true,
                Cmd::Audio(_) => {}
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
        if sure && !self.fixed && !text.trim().is_empty() {
            store::remember(&self.root, language);
        }
        self.done(text, language)
    }

    fn run_live(&mut self) -> Result<(), Stop> {
        let detector = if self.fixed { None } else { Some(load_detector(&self.root)?) };
        let mut sure = self.fixed;
        let mut wanted: Option<&'static str> = None;
        let mut check = 0;
        let mut guess = None;
        let mut heard_at = 0;
        loop {
            let language = self.language;
            let models = load_models(&self.root, language)?;
            let mut session = Session::new(&models, language, Default::default())?;
            let mut live = Live::default();
            let mut fed = 0;
            let switched = loop {
                if fed < self.audio.len() {
                    let events = session.push(&self.audio[fed..]);
                    fed = self.audio.len();
                    if live.take(events) {
                        self.emit(json!({ "type": "text", "final": live.said, "open": live.open }))?;
                    }
                }
                if let Some(d) = detector.as_ref().filter(|_| !sure && check < CHECKS.len() && (self.audio.len() >= heard_at + SR / 2)) {
                    heard_at = self.audio.len();
                    let speech = d.speech(&self.audio).unwrap_or_default();
                    if speech.len() >= CHECKS[check] {
                        check += CHECKS[check..].iter().filter(|c| speech.len() >= **c).count();
                        // One sure guess can be wrong and a switch is final, so two in a row must agree.
                        let before = std::mem::replace(&mut guess, pick(d, &speech, &store::languages(), SURE));
                        if let Some(l) = guess.filter(|_| guess == before) {
                            sure = true;
                            if l != language {
                                if self.has_model(l) {
                                    break Some(l);
                                }
                                wanted = Some(l);
                                self.need(l, false)?;
                            }
                        }
                    }
                }
                if self.finished {
                    break None;
                }
                let retry = match self.recv()? {
                    Cmd::Audio(x) => self.hear(x)?.1,
                    Cmd::Finish => {
                        self.finished = true;
                        false
                    }
                    Cmd::Retry => true,
                };
                if retry {
                    if let Some(l) = wanted.filter(|l| self.has_model(l)) {
                        wanted = None;
                        break Some(l);
                    }
                }
            };
            if let Some(l) = switched {
                self.language = l;
                if !self.finished {
                    continue;
                }
            } else {
                live.take(session.finish());
                let better = wanted.or_else(|| {
                    let d = detector.as_ref().filter(|_| !sure)?;
                    let speech = d.speech(&self.audio).unwrap_or_default();
                    let (all, installed) = last_bars(speech.len(), live.said.is_empty());
                    pick(d, &speech, &store::languages(), all).or_else(|| pick(d, &speech, &store::installed_languages(&self.root), installed))
                });
                if let Some(l) = better.filter(|l| *l != language) {
                    if self.wait_for(l)? {
                        self.language = l;
                    }
                }
            }
            if self.language == language {
                return self.heard(&live.said, language, sure);
            }
            drop(session);
            drop(models);
            let models = load_models(&self.root, self.language)?;
            let text = whole(&models, self.language, &self.audio)?;
            if text.trim().is_empty() {
                return self.heard(&live.said, language, false);
            }
            return self.heard(&text, self.language, sure);
        }
    }

    fn run_file(&mut self) -> Result<(), Stop> {
        if !self.fixed {
            let detector = load_detector(&self.root)?;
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
                match self.recv()? {
                    Cmd::Audio(x) => {
                        self.hear(x)?;
                    }
                    Cmd::Finish => self.finished = true,
                    Cmd::Retry => {}
                }
            };
            if speech.is_empty() && self.finished {
                return self.done("", "");
            }
            if let Some((code, _)) = detector.detect(&speech, &store::languages()) {
                self.language = store::supported(&code).unwrap_or(self.language);
            }
        }
        if !self.wait_for(self.language)? {
            return Err(Stop::Failed(format!("the speech model for language {:?} is not installed", self.language)));
        }
        let models = load_models(&self.root, self.language)?;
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
            match self.recv()? {
                Cmd::Audio(x) => {
                    self.hear(x)?;
                }
                Cmd::Finish => self.finished = true,
                Cmd::Retry => {}
            }
        }
    }
}

fn pick(d: &lid::Model, speech: &[f32], among: &[&'static str], bar: f32) -> Option<&'static str> {
    if speech.len() < SR / 2 {
        return None;
    }
    let (code, p) = d.detect(speech, among)?;
    if p < bar { None } else { store::supported(&code) }
}

// How sure a finished dictation must be, among every language and among the installed ones. A guess on less than two seconds is weak: it may not download a model.
fn last_bars(speech: usize, nothing_said: bool) -> (f32, f32) {
    match (speech >= CHECKS[0], nothing_said) {
        (true, true) => (0.0, 0.0),
        (true, false) => (LIKELY, SURE),
        (false, true) => (SURE, 0.0),
        (false, false) => (SURE, SURE),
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

    fn worker(root: &Path) -> (Worker, Sender<Cmd>, Receiver<Value>) {
        let (tx, commands) = channel();
        let (events, rx) = channel();
        let w = Worker { root: root.to_path_buf(), language: "en", fixed: false, live: true, resampler: Resampler::new(16_000), commands, events, audio: Vec::new(), finished: false };
        (w, tx, rx)
    }

    #[test]
    fn a_blocking_need_keeps_the_audio_and_ends_when_the_host_installs_the_model() {
        let root = store::tests::temp();
        let (mut w, tx, rx) = worker(&root);
        tx.send(Cmd::Audio(vec![0.1; 160])).unwrap();
        tx.send(Cmd::Finish).unwrap();
        tx.send(Cmd::Audio(vec![0.1; 160])).unwrap();
        let host = std::thread::spawn({
            let root = root.clone();
            move || {
                assert_eq!(rx.recv().unwrap(), json!({ "type": "need", "language": "es", "blocking": true }));
                store::tests::fake(&root, &store::model_for("es").unwrap().file);
                tx.send(Cmd::Retry).unwrap();
            }
        });
        assert!(matches!(w.wait_for("es"), Ok(true)));
        host.join().unwrap();
        assert!(w.finished);
        assert_eq!(w.audio.len(), 160);
        std::fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn a_host_that_cannot_get_the_model_is_not_asked_again() {
        let root = store::tests::temp();
        let (mut w, tx, rx) = worker(&root);
        tx.send(Cmd::Retry).unwrap();
        assert!(matches!(w.wait_for("es"), Ok(false)));
        assert_eq!(rx.try_iter().count(), 1);
        drop(tx);
        assert!(matches!(w.wait_for("es"), Err(Stop::Gone)));
        std::fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn a_weak_guess_never_replaces_words_or_downloads_for_a_very_short_dictation() {
        assert_eq!(last_bars(2 * SR, true).0, 0.0);
        assert_eq!(last_bars(2 * SR, false).0, LIKELY);
        assert_eq!(last_bars(SR, true), (SURE, 0.0));
        assert_eq!(last_bars(SR, false), (SURE, SURE));
    }

    #[test]
    fn only_a_sure_dictation_with_words_sets_the_next_starting_language() {
        let root = store::tests::temp();
        let (w, _tx, _rx) = worker(&root);
        let start = || store::starting_language(&root, "it");
        assert!(w.heard("  ", "es", true).is_ok() && w.heard("hola", "es", false).is_ok());
        assert_eq!(start(), "it");
        assert!(w.heard("hola", "es", true).is_ok());
        assert_eq!(start(), "es");
        std::fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn unknown_languages_and_rates_are_refused_before_anything_starts() {
        let start = |language: &str, rate| Dictation::start(Options { root: PathBuf::new(), language: language.into(), fixed: true, rate, live: true }).err();
        assert_eq!(start("ca", 16_000).unwrap(), "no speech model for language \"ca\"");
        assert_eq!(start("es", 100).unwrap(), "unsupported sample rate: 100");
    }
}
