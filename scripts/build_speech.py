#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CRATE = REPO / "speech"
RECORD = CRATE / "artifacts.json"
DAEMON = REPO / "alpi" / "speech" / "lib"
MODULE = REPO / "mobile" / "modules" / "alpi-speech"
XCFRAMEWORK = MODULE / "ios" / "AlpiSpeechCore.xcframework"
JNI = MODULE / "android" / "src" / "main" / "jniLibs"
GLIBC = "2.28"
ANDROID_API = 24
ABIS = {"arm64-v8a": "aarch64-linux-android", "x86_64": "x86_64-linux-android"}


def sources() -> list[Path]:
    files = [CRATE / "Cargo.toml", CRATE / "Cargo.lock", *(CRATE / "src").rglob("*"), *(CRATE / "include").rglob("*"), *(CRATE / "android").rglob("*"), *(CRATE / "vendor").rglob("*")]
    return sorted(f for f in files if f.is_file() and f.name != ".DS_Store")


def source_hash() -> str:
    h = hashlib.sha256()
    for f in sources():
        h.update(f"{f.relative_to(CRATE).as_posix()}\0".encode())
        h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def artifacts() -> list[Path]:
    return sorted(f for root in (DAEMON, DAEMON.parent / "models", MODULE / "ios" / "models", XCFRAMEWORK, JNI) for f in root.rglob("*") if f.is_file() and f.name != ".DS_Store")


def record() -> dict:
    return {"source": source_hash(), "files": {f.relative_to(REPO).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest() for f in artifacts()}}


def run(*cmd: str | Path, env: dict[str, str] | None = None) -> str:
    print("+", *cmd, flush=True)
    return subprocess.run([str(c) for c in cmd], cwd=CRATE, env={**os.environ, **(env or {})}, check=True, stdout=subprocess.PIPE, text=True).stdout.strip()


def cargo(target: str, kind: str, *, zig: str = "", env: dict[str, str] | None = None) -> Path:
    flags = " ".join(f"--remap-path-prefix={a}={b}" for a, b in ((str(REPO), "/alpi"), (str(Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo"))), "/cargo")))
    base = {"RUSTFLAGS": f"{flags} {(env or {}).pop('RUSTFLAGS', '')}".strip(), **(env or {})}
    run("cargo", "zigbuild" if zig else "rustc", "--locked", "--release", "--lib", "--target", target + zig, *([] if zig else ["--crate-type", kind]), env=base)
    return Path(os.environ.get("CARGO_TARGET_DIR", CRATE / "target")) / target / "release"


def put(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)


def macos() -> None:
    env = {"MACOSX_DEPLOYMENT_TARGET": "11.0", "RUSTFLAGS": "-C link-arg=-Wl,-install_name,@rpath/libalpispeech.dylib"}
    built = [cargo(t, "cdylib", env=dict(env)) / "libalpispeech.dylib" for t in ("aarch64-apple-darwin", "x86_64-apple-darwin")]
    DAEMON.mkdir(parents=True, exist_ok=True)
    out = DAEMON / "libalpispeech-macos.dylib"
    run("lipo", "-create", *built, "-output", out)
    run("codesign", "--force", "--sign", "-", out)


def linux() -> None:
    for name, target in (("arm64", "aarch64-unknown-linux-gnu"), ("x86_64", "x86_64-unknown-linux-gnu")):
        put(cargo(target, "cdylib", zig=f".{GLIBC}") / "libalpispeech.so", DAEMON / f"libalpispeech-linux-{name}.so")


def ios() -> None:
    env = {"IPHONEOS_DEPLOYMENT_TARGET": "15.1"}
    work = CRATE / "target" / "ios"
    args: list[str | Path] = []
    exports = work / "exports.txt"
    work.mkdir(parents=True, exist_ok=True)
    exports.write_text("_alpi_speech_*\n")
    for sdk, target, arch in (("iphoneos", "aarch64-apple-ios", "arm64"), ("iphonesimulator", "aarch64-apple-ios-sim", "arm64"), ("iphonesimulator", "x86_64-apple-ios", "x86_64")):
        lib = cargo(target, "staticlib", env=dict(env)) / "libalpispeech.a"
        out = work / sdk / arch
        out.mkdir(parents=True, exist_ok=True)
        # One object that exports only alpi_speech_*: the Rust runtime inside cannot clash with another Rust library in the app.
        triple = f"{arch}-apple-ios15.1" + ("-simulator" if sdk == "iphonesimulator" else "")
        run("xcrun", "--sdk", sdk, "clang", "-target", triple, "-nostdlib", "-r", "-Wl,-force_load," + str(lib), f"-Wl,-exported_symbols_list,{exports}", "-o", out / "speech.o")
        run("xcrun", "--sdk", sdk, "strip", "-x", "-S", out / "speech.o")
        (out / "libalpispeech.a").unlink(missing_ok=True)
        run("xcrun", "--sdk", sdk, "ar", "-rcs", out / "libalpispeech.a", out / "speech.o", env={"ZERO_AR_DATE": "1"})
    sim = work / "iphonesimulator" / "libalpispeech.a"
    run("lipo", "-create", work / "iphonesimulator/arm64/libalpispeech.a", work / "iphonesimulator/x86_64/libalpispeech.a", "-output", sim)
    headers = work / "headers"
    put(CRATE / "include" / "alpi_speech.h", headers / "alpi_speech.h")
    (headers / "module.modulemap").write_text('module AlpiSpeechCore {\n  header "alpi_speech.h"\n  export *\n}\n')
    for lib in (work / "iphoneos/arm64/libalpispeech.a", sim):
        args += ["-library", lib, "-headers", headers]
    shutil.rmtree(XCFRAMEWORK, ignore_errors=True)
    run("xcodebuild", "-create-xcframework", *args, "-output", XCFRAMEWORK)


def android() -> None:
    sdk = Path(os.environ.get("ANDROID_HOME") or Path.home() / "Library/Android/sdk")
    ndk = Path(os.environ.get("ANDROID_NDK_HOME") or max((sdk / "ndk").iterdir(), key=lambda p: [int(n) for n in p.name.split(".")]))
    tools = next((ndk / "toolchains/llvm/prebuilt").iterdir()) / "bin"
    for abi, target in ABIS.items():
        clang = tools / f"{target}{ANDROID_API}-clang"
        key = target.replace("-", "_")
        lib = cargo(target, "staticlib", env={f"CC_{key}": str(clang), f"CARGO_TARGET_{key.upper()}_LINKER": str(clang)}) / "libalpispeech.a"
        out = JNI / abi / "libalpispeech.so"
        out.parent.mkdir(parents=True, exist_ok=True)
        run(clang, "-shared", "-fPIC", "-O2", "-Wall", "-Werror", "-I", CRATE / "include", CRATE / "android" / "jni.c", lib, "-o", out, "-Wl,-soname,libalpispeech.so", "-Wl,-z,max-page-size=16384", "-Wl,--gc-sections", "-Wl,--exclude-libs,ALL", "-Wl,-s", "-ldl", "-lm")


BUILDS = {"macos": macos, "linux": linux, "ios": ios, "android": android}


def main() -> int:
    p = argparse.ArgumentParser(description="Build the speech engine for every platform that ships it. Needs macOS with Xcode, the Android NDK, cargo-zigbuild and zig.")
    p.add_argument("platforms", nargs="*", choices=[[], *BUILDS], help="default: all")
    p.add_argument("--record", action="store_true", help="only rewrite speech/artifacts.json")
    args = p.parse_args()
    if not args.record:
        before = source_hash()
        for name in args.platforms or BUILDS:
            BUILDS[name]()
        if source_hash() != before:
            sys.exit("speech/ changed during the build: run it again")
    if args.platforms and not args.record:
        print("partial build: speech/artifacts.json not updated; run --record once every platform is built from the same source")
        return 0
    RECORD.write_text(json.dumps(record(), indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
