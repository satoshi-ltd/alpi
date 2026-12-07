import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def test_the_memory_report_runs_in_a_temporary_home_and_names_the_caches(tmp_path: Path) -> None:
    out = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "measure_daemon_memory.py"), "--profiles", "2", "--sessions", "20", "--reads", "5", "--rounds", "1"],
        cwd=tmp_path, capture_output=True, text=True, timeout=300,
        env={k: v for k, v in os.environ.items() if not k.startswith("ALPI_")} | {"HOME": str(tmp_path)},
    )
    assert out.returncode == 0, out.stderr
    assert not (tmp_path / ".alpi").exists()
    report = json.loads(out.stdout)
    assert report["caches"]["row_cache"]["entries"] == 20
    assert 1 <= report["caches"]["payload_cache"]["entries"] <= report["caches"]["payload_cache"]["max"]
    assert report["rss_kib"]["after_imports"] > report["rss_kib"]["bare"]
    assert report["top_holders"]


def test_the_child_refuses_a_home_it_did_not_create(tmp_path: Path) -> None:
    home = tmp_path / "home"
    (home / ".alpi").mkdir(parents=True)
    config = home / ".alpi" / "config.yaml"
    config.write_text("model: my/precious\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ALPI_")}
    env |= {"HOME": str(home), "ALPI_HOME": str(home / ".alpi"), "ALPI_MEMORY_MEASURE_CHILD": "1"}
    out = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "measure_daemon_memory.py"), "--sessions", "2"],
        cwd=tmp_path, capture_output=True, text=True, timeout=120, env=env,
    )
    assert out.returncode != 0
    assert "refusing" in out.stderr
    assert config.read_text() == "model: my/precious\n"
    assert not (home / ".alpi" / "sessions").exists()
