use std::io::Read;
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use alpispeech::{ffi::plan, store, Dictation, Options};
use base64::Engine;
use serde_json::{json, Value};
use tauri::Manager;

const CANCELLED: &str = "cancelled";
const READ_TIMEOUT: Duration = Duration::from_secs(30);

struct Active {
    id: u64,
    root: PathBuf,
    engine: Mutex<Dictation>,
    cancelled: AtomicBool,
}

#[derive(Default)]
struct Fetch {
    done: AtomicU64,
    total: AtomicU64,
    epoch: AtomicU64,
}

static ACTIVE: Mutex<Option<Arc<Active>>> = Mutex::new(None);
static NEXT_ID: AtomicU64 = AtomicU64::new(1);
static FETCH: Fetch = Fetch { done: AtomicU64::new(0), total: AtomicU64::new(0), epoch: AtomicU64::new(0) };
// One download at a time: a second request for the same model finds it installed.
static FETCHING: Mutex<()> = Mutex::new(());

fn root(app: &tauri::AppHandle) -> Result<PathBuf, String> {
    let dir = app.path().app_local_data_dir().map_err(|e| format!("no folder for the speech model: {e}"))?.join("speech");
    std::fs::create_dir_all(&dir).map_err(|e| format!("cannot create the speech folder: {e}"))?;
    Ok(dir)
}

fn planned(root: &std::path::Path, language: &str, locale: &str) -> Result<(String, Vec<Value>), String> {
    let p = plan(root, language, locale);
    if let Some(e) = p["error"].as_str() {
        return Err(e.to_string());
    }
    Ok((p["language"].as_str().unwrap_or("en").to_string(), p["files"].as_array().cloned().unwrap_or_default()))
}

fn copy_capped(from: &mut dyn Read, to: &mut dyn std::io::Write, cap: u64, stop: &dyn Fn() -> bool, seen: &dyn Fn(u64)) -> Result<(), String> {
    let mut buf = vec![0u8; 64 * 1024];
    let mut got = 0u64;
    loop {
        if stop() {
            return Err(CANCELLED.into());
        }
        let n = from.read(&mut buf).map_err(|e| format!("the speech model download stopped: {e}"))?;
        if n == 0 {
            return Ok(());
        }
        got += n as u64;
        if got > cap {
            return Err("the speech model download is larger than expected".into());
        }
        to.write_all(&buf[..n]).map_err(|e| format!("cannot save the speech model: {e}"))?;
        seen(n as u64);
    }
}

// Never the error itself: it carries the redirected, signed address.
fn reason(e: ureq::Error) -> String {
    match e {
        ureq::Error::Status(code, _) => format!("status {code}"),
        ureq::Error::Transport(t) => t.kind().to_string(),
    }
}

fn fetch(root: &std::path::Path, language: &str, locale: &str, stop: &dyn Fn() -> bool) -> Result<String, String> {
    let _one = FETCHING.lock().unwrap_or_else(|e| e.into_inner());
    let (language, files) = planned(root, language, locale)?;
    FETCH.done.store(0, Ordering::Relaxed);
    FETCH.total.store(files.iter().filter_map(|f| f["bytes"].as_u64()).sum(), Ordering::Relaxed);
    let agent = ureq::AgentBuilder::new().timeout_connect(READ_TIMEOUT).timeout_read(READ_TIMEOUT).https_only(true).build();
    for f in &files {
        if stop() {
            return Err(CANCELLED.into());
        }
        let (name, url) = (f["name"].as_str().unwrap_or(""), f["url"].as_str().unwrap_or(""));
        let part = root.join(format!("{}.download", uuid::Uuid::new_v4()));
        let result = agent
            .get(url)
            .call()
            .map_err(|e| format!("cannot download the speech model: {}", reason(e)))
            .and_then(|r| {
                let mut out = std::fs::File::create(&part).map_err(|e| format!("cannot save the speech model: {e}"))?;
                copy_capped(&mut r.into_reader(), &mut out, f["bytes"].as_u64().unwrap_or(0), stop, &|n| {
                    FETCH.done.fetch_add(n, Ordering::Relaxed);
                })
            })
            .and_then(|_| store::install(root, name, &part));
        let _ = std::fs::remove_file(&part);
        result?;
    }
    Ok(language)
}

fn active(id: u64) -> Result<Arc<Active>, String> {
    ACTIVE.lock().unwrap_or_else(|e| e.into_inner()).as_ref().filter(|a| a.id == id).cloned().ok_or_else(|| CANCELLED.to_string())
}

fn close(id: u64) {
    let mut slot = ACTIVE.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(a) = slot.take_if(|a| a.id == id) {
        a.cancelled.store(true, Ordering::Relaxed);
    }
}

// Two starts can finish out of order: the one asked for last wins.
fn open(new: Arc<Active>) -> Result<u64, String> {
    let mut slot = ACTIVE.lock().unwrap_or_else(|e| e.into_inner());
    if slot.as_ref().is_some_and(|a| a.id > new.id) {
        return Err(CANCELLED.into());
    }
    let id = new.id;
    if let Some(old) = slot.replace(new) {
        old.cancelled.store(true, Ordering::Relaxed);
    }
    Ok(id)
}

fn next(a: &Active, wait: Duration) -> Option<Value> {
    a.engine.lock().unwrap_or_else(|e| e.into_inner()).next(wait)
}

fn download_for(a: &Arc<Active>, language: &str) -> Result<(), String> {
    fetch(&a.root, language, "", &|| a.cancelled.load(Ordering::Relaxed))?;
    a.engine.lock().unwrap_or_else(|e| e.into_inner()).retry();
    Ok(())
}

fn failure(event: &Value) -> Option<String> {
    match event["type"].as_str() {
        Some("error") => Some(event["detail"].as_str().unwrap_or("the speech engine failed").to_string()),
        Some("end") => Some("the speech engine stopped unexpectedly".to_string()),
        _ => None,
    }
}

fn drain(a: &Arc<Active>) -> Result<Option<Value>, String> {
    let mut latest = None;
    while let Some(event) = next(a, Duration::ZERO) {
        if let Some(e) = failure(&event) {
            close(a.id);
            return Err(e);
        }
        match event["type"].as_str() {
            Some("text") => latest = Some(event),
            Some("need") => {
                let (a, language) = (a.clone(), event["language"].as_str().unwrap_or("").to_string());
                std::thread::spawn(move || {
                    if let Err(e) = download_for(&a, &language) {
                        eprintln!("[speech] {e}");
                    }
                });
            }
            _ => {}
        }
    }
    Ok(latest)
}

fn settle(a: &Arc<Active>) -> Result<Value, String> {
    a.engine.lock().unwrap_or_else(|e| e.into_inner()).finish();
    let mut missed: Option<String> = None;
    loop {
        if a.cancelled.load(Ordering::Relaxed) {
            return Err(CANCELLED.into());
        }
        let Some(mut event) = next(a, Duration::from_millis(100)) else { continue };
        if let Some(e) = failure(&event) {
            return Err(e);
        }
        match event["type"].as_str() {
            Some("done") => {
                if let Some(e) = missed {
                    if event["text"].as_str().unwrap_or("").is_empty() {
                        return Err(e);
                    }
                    event["warning"] = e.into();
                }
                return Ok(event);
            }
            Some("need") if missed.is_some() => a.engine.lock().unwrap_or_else(|e| e.into_inner()).retry(),
            Some("need") => {
                if let Err(e) = download_for(a, event["language"].as_str().unwrap_or("")) {
                    if e == CANCELLED {
                        return Err(e);
                    }
                    // A retry without the model tells the engine to finish in the language it has.
                    missed = Some(e);
                    a.engine.lock().unwrap_or_else(|e| e.into_inner()).retry();
                }
            }
            _ => {}
        }
    }
}

fn samples(data: &str) -> Result<Vec<f32>, String> {
    let bytes = base64::engine::general_purpose::STANDARD.decode(data).map_err(|e| format!("invalid audio: {e}"))?;
    Ok(bytes.chunks_exact(2).map(|b| i16::from_le_bytes([b[0], b[1]]) as f32 / 32768.0).collect())
}

async fn off_main<T: Send + 'static>(f: impl FnOnce() -> Result<T, String> + Send + 'static) -> Result<T, String> {
    tauri::async_runtime::spawn_blocking(f).await.map_err(|e| format!("join: {e}"))?
}

#[tauri::command]
pub async fn speech_plan(app: tauri::AppHandle, locale: String) -> Result<Value, String> {
    off_main(move || {
        let (language, files) = planned(&root(&app)?, "", &locale)?;
        Ok(json!({ "language": language, "bytes": files.iter().filter_map(|f| f["bytes"].as_u64()).sum::<u64>() }))
    })
    .await
}

#[tauri::command]
pub async fn speech_prepare(app: tauri::AppHandle, language: String) -> Result<(), String> {
    let epoch = FETCH.epoch.load(Ordering::SeqCst);
    off_main(move || fetch(&root(&app)?, &language, "", &|| FETCH.epoch.load(Ordering::SeqCst) != epoch).map(|_| ())).await
}

#[tauri::command]
pub fn speech_prepare_cancel() {
    FETCH.epoch.fetch_add(1, Ordering::SeqCst);
}

#[tauri::command]
pub fn speech_progress() -> Value {
    json!({ "done": FETCH.done.load(Ordering::Relaxed), "total": FETCH.total.load(Ordering::Relaxed) })
}

#[tauri::command]
pub async fn dictation_start(app: tauri::AppHandle, language: String, rate: u32) -> Result<u64, String> {
    let id = NEXT_ID.fetch_add(1, Ordering::Relaxed);
    off_main(move || {
        let root = root(&app)?;
        let engine = Dictation::start(Options { root: root.clone(), language, fixed: false, rate, live: true })?;
        open(Arc::new(Active { id, root, engine: Mutex::new(engine), cancelled: AtomicBool::new(false) }))
    })
    .await
}

#[tauri::command]
pub async fn dictation_push(id: u64, data: String) -> Result<Option<Value>, String> {
    off_main(move || {
        let a = active(id)?;
        a.engine.lock().unwrap_or_else(|e| e.into_inner()).push(samples(&data)?);
        drain(&a)
    })
    .await
}

#[tauri::command]
pub async fn dictation_finish(id: u64) -> Result<Value, String> {
    off_main(move || {
        let a = active(id)?;
        let out = settle(&a);
        close(id);
        out
    })
    .await
}

#[tauri::command]
pub async fn dictation_cancel(id: u64) -> Result<(), String> {
    off_main(move || {
        close(id);
        Ok(())
    })
    .await
}

#[cfg(test)]
mod tests {
    use super::*;

    fn temp() -> PathBuf {
        let d = std::env::temp_dir().join(format!("alpi-speech-{}", uuid::Uuid::new_v4()));
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    #[test]
    fn reads_little_endian_sixteen_bit_samples() {
        let data = base64::engine::general_purpose::STANDARD.encode([0u8, 0, 0, 64, 0, 192]);
        assert_eq!(samples(&data).unwrap(), vec![0.0, 0.5, -0.5]);
        assert!(samples("not base64!").is_err());
    }

    #[test]
    fn a_download_stops_when_cancelled_or_larger_than_the_manifest_says() {
        let body = vec![7u8; 200_000];
        let mut out = Vec::new();
        assert_eq!(copy_capped(&mut &body[..], &mut out, 200_000, &|| false, &|_| {}), Ok(()));
        assert_eq!(out.len(), 200_000);
        assert!(copy_capped(&mut &body[..], &mut Vec::new(), 1_000, &|| false, &|_| {}).unwrap_err().contains("larger"));
        assert_eq!(copy_capped(&mut &body[..], &mut Vec::new(), 200_000, &|| true, &|_| {}).unwrap_err(), CANCELLED);
    }

    #[test]
    fn a_fresh_machine_plans_both_detectors_and_the_locale_s_model() {
        let d = temp();
        let (language, files) = planned(&d, "", "es-ES").unwrap();
        assert_eq!(language, "es");
        assert_eq!(files.iter().map(|f| f["name"].as_str().unwrap()).collect::<Vec<_>>(), ["silero_vad.onnx", "tinylid.bin", "en-es-it-pt.tzf"]);
        assert!(files.iter().all(|f| f["url"].as_str().unwrap().starts_with("https://huggingface.co/")));
        std::fs::remove_dir_all(d).unwrap();
    }

    #[test]
    fn cancelling_ends_a_dictation_and_an_old_id_never_reaches_the_new_one() {
        let d = temp();
        let start = |id: u64| {
            let engine = Dictation::start(Options { root: d.clone(), language: "es".into(), fixed: true, rate: 48_000, live: true }).unwrap();
            open(Arc::new(Active { id, root: d.clone(), engine: Mutex::new(engine), cancelled: AtomicBool::new(false) }))
        };
        start(9_001).unwrap();
        let first = active(9_001).unwrap();
        start(9_002).unwrap();
        assert!(first.cancelled.load(Ordering::Relaxed));
        assert_eq!(settle(&first).unwrap_err(), CANCELLED);
        assert_eq!(start(9_000).unwrap_err(), CANCELLED);
        close(9_001);
        assert!(active(9_001).is_err());
        let second = active(9_002).unwrap();
        assert!(settle(&second).unwrap_err().contains("cannot load the speech model"));
        close(9_002);
        std::fs::remove_dir_all(d).unwrap();
    }
}
