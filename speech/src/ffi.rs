use std::ffi::{c_char, CStr, CString};
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::path::PathBuf;
use std::time::Duration;

use serde_json::json;

use crate::{store, Dictation, Options};

unsafe fn text(p: *const c_char) -> String {
    if p.is_null() { String::new() } else { CStr::from_ptr(p).to_string_lossy().into_owned() }
}

fn give(s: String) -> *mut c_char {
    CString::new(s.replace('\0', "")).map_or(std::ptr::null_mut(), CString::into_raw)
}

fn guarded(f: impl FnOnce() -> String) -> *mut c_char {
    give(catch_unwind(AssertUnwindSafe(f)).unwrap_or_else(|_| "the speech engine stopped unexpectedly".into()))
}

/// Every string is null or NUL-terminated UTF-8. Returned strings go back through `alpi_speech_text_free`.
#[no_mangle]
pub unsafe extern "C" fn alpi_speech_plan(root: *const c_char, language: *const c_char, locale: *const c_char) -> *mut c_char {
    let (root, asked, locale) = (PathBuf::from(text(root)), text(language), text(locale));
    guarded(move || plan(&root, &asked, &locale).to_string())
}

pub fn plan(root: &std::path::Path, asked: &str, locale: &str) -> serde_json::Value {
    store::sweep_abandoned(root);
    let language = if asked.is_empty() { Some(store::starting_language(root, locale)) } else { store::supported(asked) };
    match language {
        None => json!({ "error": format!("no speech model for language {asked:?}") }),
        Some(l) => json!({
            "language": l,
            "files": store::missing(root, l).iter().map(|f| json!({ "name": f.name, "url": store::url(f), "bytes": f.gz_size })).collect::<Vec<_>>(),
        }),
    }
}

/// As `alpi_speech_plan`. Returns null when the file is installed, else the reason.
#[no_mangle]
pub unsafe extern "C" fn alpi_speech_install(root: *const c_char, name: *const c_char, gz: *const c_char) -> *mut c_char {
    let (root, name, gz) = (PathBuf::from(text(root)), text(name), PathBuf::from(text(gz)));
    match catch_unwind(AssertUnwindSafe(|| store::install(&root, &name, &gz))) {
        Ok(Ok(())) => std::ptr::null_mut(),
        Ok(Err(e)) => give(e),
        Err(_) => give("the speech engine stopped unexpectedly".into()),
    }
}

#[no_mangle]
pub unsafe extern "C" fn alpi_speech_start(root: *const c_char, language: *const c_char, fixed: i32, rate: u32, live: i32) -> *mut Dictation {
    let o = Options { root: PathBuf::from(text(root)), language: text(language), fixed: fixed != 0, rate, live: live != 0 };
    match catch_unwind(AssertUnwindSafe(|| Dictation::start(o))) {
        Ok(Ok(d)) => Box::into_raw(Box::new(d)),
        _ => std::ptr::null_mut(),
    }
}

#[no_mangle]
pub unsafe extern "C" fn alpi_speech_push(d: *const Dictation, samples: *const f32, n: usize) {
    if let (Some(d), false) = (d.as_ref(), samples.is_null() || n == 0) {
        d.push(std::slice::from_raw_parts(samples, n).to_vec());
    }
}

#[no_mangle]
pub unsafe extern "C" fn alpi_speech_finish(d: *const Dictation) {
    if let Some(d) = d.as_ref() {
        d.finish();
    }
}

#[no_mangle]
pub unsafe extern "C" fn alpi_speech_retry(d: *const Dictation) {
    if let Some(d) = d.as_ref() {
        d.retry();
    }
}

/// `d` is null or a live handle, read from one thread at a time. Null after `wait_ms` without an event.
#[no_mangle]
pub unsafe extern "C" fn alpi_speech_next(d: *const Dictation, wait_ms: u32) -> *mut c_char {
    d.as_ref().and_then(|d| d.next(Duration::from_millis(wait_ms as u64))).map_or(std::ptr::null_mut(), |v| give(v.to_string()))
}

/// `d` is null or a handle nobody else is using; it is gone afterwards.
#[no_mangle]
pub unsafe extern "C" fn alpi_speech_free(d: *mut Dictation) {
    if !d.is_null() {
        drop(Box::from_raw(d));
    }
}

#[no_mangle]
pub unsafe extern "C" fn alpi_speech_text_free(s: *mut c_char) {
    if !s.is_null() {
        drop(CString::from_raw(s));
    }
}
