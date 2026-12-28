from __future__ import annotations

import json
from pathlib import Path
import subprocess

from mrclean.cli import main
from mrclean.doctor import format_doctor_report, run_doctor


def _init_git_repo(repo_dir: Path) -> None:
    repo_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo_dir, check=True, capture_output=True)
    (repo_dir / "README.md").write_text("# demo\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo_dir, check=True, capture_output=True)


def _write_config(path: Path, repo_local_path: Path | None) -> None:
    local_line = f'local_path = "{repo_local_path.as_posix()}"\n' if repo_local_path else ""
    path.write_text(
        f"""
name = "test-mrclean"

[model]
provider = "openai"
name = "gpt-4o-mini"

[policy]
dry_run = true

[[repositories]]
name = "owner/demo"
base_branch = "main"
{local_line}""".strip()
        + "\n",
        encoding="utf-8",
    )


def test_doctor_healthy_repo_and_json_cli(tmp_path: Path, capsys) -> None:
    repo_dir = tmp_path / "demo-repo"
    _init_git_repo(repo_dir)
    cfg_path = tmp_path / "mrclean.toml"
    _write_config(cfg_path, repo_dir)

    rc = main(["doctor", "--config", str(cfg_path), "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["healthy"] is True
    by_name = {c["name"]: c for c in payload["checks"]}
    assert by_name["python"]["status"] == "ok"
    assert by_name["config"]["status"] == "ok"
    assert by_name["repo:owner/demo"]["status"] == "ok"
    assert by_name["repo:owner/demo"]["metadata"]["clean"] is True
    assert "sdks" in by_name["optional-sdks"]["metadata"]


def test_doctor_dirty_repo_warns_but_remains_healthy(tmp_path: Path, capsys) -> None:
    repo_dir = tmp_path / "dirty-repo"
    _init_git_repo(repo_dir)
    (repo_dir / "untracked.txt").write_text("dirty\n", encoding="utf-8")
    cfg_path = tmp_path / "mrclean.toml"
    _write_config(cfg_path, repo_dir)

    rc = main(["doctor", "--config", str(cfg_path), "--no-color"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "[WARN] repo:owner/demo:" in out
    assert "Overall: HEALTHY" in out
    assert "\x1b[" not in out


def test_doctor_missing_repo_path_fails(tmp_path: Path, capsys) -> None:
    missing_dir = tmp_path / "does-not-exist"
    cfg_path = tmp_path / "mrclean.toml"
    _write_config(cfg_path, missing_dir)

    rc = main(["doctor", "--config", str(cfg_path), "--json"])
    assert rc == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["healthy"] is False
    by_name = {c["name"]: c for c in payload["checks"]}
    assert by_name["repo:owner/demo"]["status"] == "fail"


def test_doctor_non_git_directory_fails(tmp_path: Path) -> None:
    plain_dir = tmp_path / "plain-dir"
    plain_dir.mkdir()
    cfg_path = tmp_path / "mrclean.toml"
    _write_config(cfg_path, plain_dir)

    report = run_doctor(config_path=cfg_path)
    assert report.healthy is False
    by_name = {c.name: c for c in report.checks}
    assert by_name["repo:owner/demo"].status == "fail"
    assert "not a git repository" in by_name["repo:owner/demo"].detail


def test_doctor_invalid_or_missing_config_fails(tmp_path: Path, capsys) -> None:
    missing_cfg = tmp_path / "missing.toml"
    rc_missing = main(["doctor", "--config", str(missing_cfg), "--no-color"])
    assert rc_missing == 1
    out_missing = capsys.readouterr().out
    assert "[FAIL] config:" in out_missing
    assert "Overall: UNHEALTHY" in out_missing

    bad_cfg = tmp_path / "bad.toml"
    bad_cfg.write_text("not = [valid toml", encoding="utf-8")
    rc_bad = main(["doctor", "--config", str(bad_cfg), "--json"])
    assert rc_bad == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["healthy"] is False


def test_doctor_without_config_succeeds_and_color_formatting(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    report = run_doctor()
    assert report.healthy is True
    colored = format_doctor_report(report, use_color=True)
    plain = format_doctor_report(report, use_color=False)
    assert "\x1b[" in colored
    assert "\x1b[" not in plain
