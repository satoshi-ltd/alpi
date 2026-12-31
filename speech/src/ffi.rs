use std::ffi::{c_char, CStr, CString};
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::path::PathBuf;
use std::time::Duration;

use crate::{Dictation, Options};

unsafe fn text(p: *const c_char) -> String {
    if p.is_null() { String::new() } else { CStr::from_ptr(p).to_string_lossy().into_owned() }
}

fn give(s: String) -> *mut c_char {
    CString::new(s.replace('\0', "")).map_or(std::ptr::null_mut(), CString::into_raw)
}

/// Every string is null or NUL-terminated UTF-8; `state` and `language` may be empty. On failure returns null and sets `error`, which goes back through `alpi_speech_text_free`.
#[no_mangle]
pub unsafe extern "C" fn alpi_speech_start(models: *const c_char, state: *const c_char, language: *const c_char, locale: *const c_char, rate: u32, live: i32, error: *mut *mut c_char) -> *mut Dictation {
    let state = Some(text(state)).filter(|s| !s.is_empty()).map(PathBuf::from);
    let o = Options { models: PathBuf::from(text(models)), state, language: text(language), locale: text(locale), rate, live: live != 0 };
    let reason = match catch_unwind(AssertUnwindSafe(|| Dictation::start(o))) {
        Ok(Ok(d)) => return Box::into_raw(Box::new(d)),
        Ok(Err(e)) => e,
        Err(_) => "the speech engine stopped unexpectedly".into(),
    };
    if !error.is_null() {
        *error = give(reason);
    }
    std::ptr::null_mut()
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
