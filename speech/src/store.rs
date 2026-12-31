use std::fs;
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::time::Duration;

use sha2::{Digest, Sha256};

use crate::manifest::{File, Model, LID, MODELS, REVISION, VAD};

const MAX_RAW: u64 = 128 * 1024 * 1024;
const LANGUAGE: &str = "language";
const ABANDONED: Duration = Duration::from_secs(24 * 3600);

pub fn dir(root: &Path) -> PathBuf {
    root.join(&REVISION[..12])
}

pub fn url(f: &File) -> String {
    format!("https://huggingface.co/TelegramMessenger/TinyASR/resolve/{REVISION}/models/{}.gz", f.name)
}

pub fn model_for(language: &str) -> Option<&'static Model> {
    MODELS.iter().find(|m| m.languages.contains(&language))
}

pub fn languages() -> Vec<&'static str> {
    MODELS.iter().flat_map(|m| m.languages.iter().copied()).collect()
}

pub fn supported(code: &str) -> Option<&'static str> {
    let base = code.trim().split(['-', '_']).next().unwrap_or("").to_ascii_lowercase();
    let base = match base.as_str() {
        "nb" | "nn" => "no",
        "iw" => "he",
        "in" => "id",
        "fil" | "" => return None,
        b => b,
    };
    languages().into_iter().find(|l| *l == base)
}

pub fn installed(root: &Path, f: &File) -> bool {
    dir(root).join(f.name).is_file()
}

pub fn installed_languages(root: &Path) -> Vec<&'static str> {
    MODELS.iter().filter(|m| installed(root, &m.file)).flat_map(|m| m.languages.iter().copied()).collect()
}

pub fn missing(root: &Path, language: &str) -> Vec<&'static File> {
    let model = model_for(language).map(|m| &m.file);
    [Some(&VAD), Some(&LID), model].into_iter().flatten().filter(|f| !installed(root, f)).collect()
}

pub fn starting_language(root: &Path, locale: &str) -> &'static str {
    fs::read_to_string(root.join(LANGUAGE)).ok().and_then(|s| supported(&s)).or_else(|| supported(locale)).unwrap_or("en")
}

pub fn remember(root: &Path, language: &str) {
    let _ = fs::write(root.join(LANGUAGE), language);
}

// Leftovers of a killed download. Another process may own a recent one, so only old ones go.
pub fn sweep(root: &Path, older_than: Duration) {
    for entry in [root.to_path_buf(), dir(root)].iter().filter_map(|d| fs::read_dir(d).ok()).flatten().flatten() {
        let name = entry.file_name().to_string_lossy().into_owned();
        let old = entry.metadata().and_then(|m| m.modified()).is_ok_and(|t| t.elapsed().is_ok_and(|age| age >= older_than));
        if old && name.starts_with("download-") {
            let _ = fs::remove_dir_all(entry.path());
        } else if old && (name.ends_with(".download") || name.ends_with(".part")) {
            let _ = fs::remove_file(entry.path());
        }
    }
}

pub fn sweep_abandoned(root: &Path) {
    sweep(root, ABANDONED);
}

pub fn install(root: &Path, name: &str, gz: &Path) -> Result<(), String> {
    let known = [&VAD, &LID].into_iter().chain(MODELS.iter().map(|m| &m.file)).find(|f| f.name == name);
    let f = known.ok_or_else(|| format!("unknown speech file: {name}"))?;
    let packed = fs::read(gz).map_err(|e| format!("cannot read the download: {e}"))?;
    let digest: String = Sha256::digest(&packed).iter().map(|b| format!("{b:02x}")).collect();
    if digest != f.sha256 {
        return Err(format!("{name} does not match its checksum"));
    }
    let mut raw = Vec::new();
    flate2::read::GzDecoder::new(&packed[..]).take(MAX_RAW).read_to_end(&mut raw).map_err(|e| format!("cannot unpack {name}: {e}"))?;
    let dir = dir(root);
    fs::create_dir_all(&dir).map_err(|e| format!("cannot create the speech folder: {e}"))?;
    static SEQ: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0);
    let part = dir.join(format!("{name}.{}.{}.part", std::process::id(), SEQ.fetch_add(1, std::sync::atomic::Ordering::Relaxed)));
    let written = fs::File::create(&part).and_then(|mut out| out.write_all(&raw).and_then(|_| out.sync_all())).and_then(|_| fs::rename(&part, dir.join(name)));
    if let Err(e) = written {
        let _ = fs::remove_file(&part);
        return Err(format!("cannot save {name}: {e}"));
    }
    Ok(())
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;

    pub fn temp() -> PathBuf {
        static SEQ: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0);
        let d = std::env::temp_dir().join(format!("alpi-speech-core-{}-{}", std::process::id(), SEQ.fetch_add(1, std::sync::atomic::Ordering::Relaxed)));
        fs::create_dir_all(&d).unwrap();
        d
    }

    pub fn fake(root: &Path, f: &File) {
        fs::create_dir_all(dir(root)).unwrap();
        fs::write(dir(root).join(f.name), b"model").unwrap();
    }

    #[test]
    fn a_download_that_does_not_match_is_never_visible() {
        let root = temp();
        let gz = root.join("x.gz");
        fs::write(&gz, b"tampered").unwrap();
        assert!(install(&root, VAD.name, &gz).unwrap_err().contains("does not match its checksum"));
        assert!(install(&root, "../language", &gz).unwrap_err().contains("unknown speech file"));
        assert!(!dir(&root).exists());
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn only_what_is_missing_is_planned_and_the_last_language_wins_over_the_locale() {
        let root = temp();
        assert_eq!(starting_language(&root, "fr_FR"), "fr");
        assert_eq!(starting_language(&root, "ca-ES"), "en");
        remember(&root, "es");
        assert_eq!(starting_language(&root, "fr_FR"), "es");
        fake(&root, &VAD);
        fake(&root, &LID);
        assert_eq!(missing(&root, "es").iter().map(|f| f.name).collect::<Vec<_>>(), ["en-es-it-pt.tzf"]);
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn a_sweep_removes_old_leftovers_and_nothing_else() {
        let root = temp();
        fake(&root, &VAD);
        remember(&root, "es");
        fs::write(root.join("a.download"), b"").unwrap();
        fs::create_dir(root.join("download-b")).unwrap();
        fs::write(dir(&root).join("c.part"), b"").unwrap();
        sweep_abandoned(&root);
        assert!(root.join("a.download").exists());
        sweep(&root, Duration::ZERO);
        assert!(!root.join("a.download").exists() && !root.join("download-b").exists() && !dir(&root).join("c.part").exists());
        assert!(installed(&root, &VAD) && root.join(LANGUAGE).exists());
        fs::remove_dir_all(root).unwrap();
    }
}
