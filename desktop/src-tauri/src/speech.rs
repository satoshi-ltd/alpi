use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex, MutexGuard};
use std::time::Duration;

use alpispeech::{Dictation, Options};
use base64::Engine;
use serde_json::Value;
use tauri::Manager;

const CANCELLED: &str = "cancelled";

struct Active {
    id: u64,
    engine: Mutex<Dictation>,
    cancelled: AtomicBool,
}

impl Active {
    fn new(id: u64, engine: Dictation) -> Arc<Active> {
        Arc::new(Active { id, engine: Mutex::new(engine), cancelled: AtomicBool::new(false) })
    }

    fn engine(&self) -> MutexGuard<'_, Dictation> {
        self.engine.lock().unwrap_or_else(|e| e.into_inner())
    }
}

static ACTIVE: Mutex<Option<Arc<Active>>> = Mutex::new(None);
static NEXT_ID: AtomicU64 = AtomicU64::new(1);

fn slot() -> MutexGuard<'static, Option<Arc<Active>>> {
    ACTIVE.lock().unwrap_or_else(|e| e.into_inner())
}

fn active(id: u64) -> Result<Arc<Active>, String> {
    slot().as_ref().filter(|a| a.id == id).cloned().ok_or_else(|| CANCELLED.to_string())
}

fn close(id: u64) {
    if let Some(a) = slot().take_if(|a| a.id == id) {
        a.cancelled.store(true, Ordering::Relaxed);
    }
}

// Two starts can finish out of order: the one asked for last wins.
fn open(new: Arc<Active>) -> Result<u64, String> {
    let mut slot = slot();
    if slot.as_ref().is_some_and(|a| a.id > new.id) {
        return Err(CANCELLED.into());
    }
    let id = new.id;
    if let Some(old) = slot.replace(new) {
        old.cancelled.store(true, Ordering::Relaxed);
    }
    Ok(id)
}

fn failure(event: &Value) -> Option<String> {
    match event["type"].as_str() {
        Some("error") => Some(event["detail"].as_str().unwrap_or("the speech engine failed").to_string()),
        Some("end") => Some("the speech engine stopped unexpectedly".to_string()),
        _ => None,
    }
}

fn drain(a: &Active) -> Result<Option<Value>, String> {
    let mut latest = None;
    let engine = a.engine();
    while let Some(event) = engine.next(Duration::ZERO) {
        if let Some(e) = failure(&event) {
            close(a.id);
            return Err(e);
        }
        if event["type"] == "text" {
            latest = Some(event);
        }
    }
    Ok(latest)
}

fn settle(a: &Active) -> Result<Value, String> {
    a.engine().finish();
    loop {
        if a.cancelled.load(Ordering::Relaxed) {
            return Err(CANCELLED.into());
        }
        let Some(event) = a.engine().next(Duration::from_millis(100)) else { continue };
        if let Some(e) = failure(&event) {
            return Err(e);
        }
        if event["type"] == "done" {
            return Ok(event);
        }
    }
}

fn samples(data: &str) -> Result<Vec<f32>, String> {
    let bytes = base64::engine::general_purpose::STANDARD.decode(data).map_err(|e| format!("invalid audio: {e}"))?;
    Ok(bytes.chunks_exact(2).map(|b| i16::from_le_bytes([b[0], b[1]]) as f32 / 32768.0).collect())
}

fn folders(app: &tauri::AppHandle) -> Result<(PathBuf, PathBuf), String> {
    let models = app.path().resource_dir().map_err(|e| format!("cannot find the speech model: {e}"))?.join("speech-models");
    let state = app.path().app_local_data_dir().map_err(|e| format!("cannot find the app's folder: {e}"))?;
    let _ = std::fs::create_dir_all(&state);
    Ok((models, state))
}

async fn off_main<T: Send + 'static>(f: impl FnOnce() -> Result<T, String> + Send + 'static) -> Result<T, String> {
    tauri::async_runtime::spawn_blocking(f).await.map_err(|e| format!("join: {e}"))?
}

#[tauri::command]
pub async fn dictation_start(app: tauri::AppHandle, locale: String, rate: u32) -> Result<u64, String> {
    let id = NEXT_ID.fetch_add(1, Ordering::Relaxed);
    off_main(move || {
        let (models, state) = folders(&app)?;
        open(Active::new(id, Dictation::start(Options { models, state: Some(state), language: String::new(), locale, rate, live: true })?))
    })
    .await
}

#[tauri::command]
pub async fn dictation_push(id: u64, data: String) -> Result<Option<Value>, String> {
    off_main(move || {
        let a = active(id)?;
        a.engine().push(samples(&data)?);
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

    #[test]
    fn reads_little_endian_sixteen_bit_samples() {
        let data = base64::engine::general_purpose::STANDARD.encode([0u8, 0, 0, 64, 0, 192]);
        assert_eq!(samples(&data).unwrap(), vec![0.0, 0.5, -0.5]);
        assert!(samples("not base64!").is_err());
    }

    #[test]
    fn cancelling_ends_a_dictation_and_an_old_id_never_reaches_the_new_one() {
        let start = |id: u64| {
            let o = Options { models: "/nowhere".into(), state: None, language: "es".into(), locale: String::new(), rate: 48_000, live: true };
            open(Active::new(id, Dictation::start(o).unwrap()))
        };
        start(9_001).unwrap();
        let first = active(9_001).unwrap();
        start(9_002).unwrap();
        assert!(first.cancelled.load(Ordering::Relaxed));
        assert_eq!(settle(&first).unwrap_err(), CANCELLED);
        assert_eq!(start(9_000).unwrap_err(), CANCELLED);
        close(9_001);
        assert!(active(9_001).is_err());
        assert!(settle(&active(9_002).unwrap()).unwrap_err().contains("cannot load the speech model"));
        close(9_002);
    }

    #[test]
    fn the_app_bundles_every_file_the_engine_loads() {
        let conf: Value = serde_json::from_str(include_str!("../tauri.conf.json")).unwrap();
        let bundled = conf["bundle"]["resources"].as_object().unwrap();
        let shipped = std::fs::read_dir("../../alpi/speech/models").unwrap();
        for name in shipped.map(|f| f.unwrap().file_name().to_string_lossy().into_owned()).filter(|n| !n.starts_with('.')) {
            assert_eq!(bundled[&format!("../../alpi/speech/models/{name}")], format!("speech-models/{name}"));
        }
    }
}
