from __future__ import annotations

import json

import pytest

from mrclean.cli import main
from mrclean.config import MrCleanConfig, sample_config
from mrclean.previews import PREVIEW_ARTIFACT_TYPE, load_preview_artifact

BOM = b"\xef\xbb\xbf"


@pytest.fixture()
def cfg(tmp_path):
    path = tmp_path / "mrclean.toml"
    path.write_text(sample_config(), encoding="utf-8")
    return path


# --- BOM handling ----------------------------------------------------------


def test_config_with_utf8_bom_loads(tmp_path):
    path = tmp_path / "bom.toml"
    path.write_bytes(BOM + sample_config().encode("utf-8"))
    config = MrCleanConfig.from_toml(path)
    assert config.name == MrCleanConfig.from_toml_text(sample_config()).name


def test_config_text_with_bom_loads():
    assert MrCleanConfig.from_toml_text("\ufeff" + sample_config()).name


def test_validate_accepts_bom_config(tmp_path, capsys):
    path = tmp_path / "bom.toml"
    path.write_bytes(BOM + sample_config().encode("utf-8"))
    assert main(["--no-color", "validate", str(path)]) == 0
    assert "Config valid" in capsys.readouterr().out


def _bundle_payload():
    return {
        "repository": "a/b",
        "number": 1,
        "branch": "main",
        "status": "ready",
        "summary": "s",
        "operations": [],
    }


@pytest.mark.parametrize(
    "payload",
    [
        {"artifact_type": PREVIEW_ARTIFACT_TYPE, "bundles": [_bundle_payload()]},
        _bundle_payload(),
        [_bundle_payload()],
    ],
)
def test_preview_artifact_with_bom_loads(tmp_path, payload):
    plain = tmp_path / "plain.json"
    bom = tmp_path / "bom.json"
    data = json.dumps(payload).encode("utf-8")
    plain.write_bytes(data)
    bom.write_bytes(BOM + data)
    assert load_preview_artifact(bom) == load_preview_artifact(plain)
    assert len(load_preview_artifact(bom).bundles) == 1


# --- clean CLI errors for config problems ----------------------------------


@pytest.mark.parametrize(
    "command",
    ["plan", "scan", "dispatch", "assess", "run", "propose", "intent", "materialize", "draft", "preview", "watch"],
)
def test_missing_config_is_clean_error(tmp_path, capsys, command):
    missing = tmp_path / "missing.toml"
    argv = [command, str(missing)]
    if command == "plan":
        argv += ["--repo", "a/b", "--goal", "x"]
    assert main(argv) == 1
    err = capsys.readouterr().err
    assert "file not found" in err
    assert "missing.toml" in err
    assert "Traceback" not in err


def test_config_path_that_is_a_directory(tmp_path, capsys):
    assert main(["scan", str(tmp_path)]) == 1
    assert "directory" in capsys.readouterr().err


def test_invalid_toml_is_clean_error(tmp_path, capsys):
    bad = tmp_path / "bad.toml"
    bad.write_text("not = [valid\n", encoding="utf-8")
    assert main(["scan", str(bad)]) == 1
    err = capsys.readouterr().err
    assert "invalid TOML" in err
    assert "bad.toml" in err


def test_invalid_config_values_are_clean_error(cfg, capsys):
    cfg.write_text(sample_config().replace("temperature = 0.1", "temperature = -0.5", 1), encoding="utf-8")
    assert main(["scan", str(cfg)]) == 1
    err = capsys.readouterr().err
    assert "temperature" in err
    assert "Traceback" not in err


def test_apply_missing_config_is_clean_error(tmp_path, capsys):
    preview = tmp_path / "p.json"
    preview.write_text("{}", encoding="utf-8")
    rc = main(["apply", str(tmp_path / "missing.toml"), "--execute", "--preview-file", str(preview)])
    assert rc == 1
    assert "file not found" in capsys.readouterr().err


# --- malformed preview artifacts -------------------------------------------


@pytest.mark.parametrize("content", ["{}", '{"bundles": [{"repository": 1}]}', '{"artifact_type": "x", "bundles": [{}]}'])
def test_apply_malformed_preview_artifact_is_clean_error(cfg, tmp_path, capsys, content):
    preview = tmp_path / "p.json"
    preview.write_text(content, encoding="utf-8")
    rc = main(["apply", str(cfg), "--execute", "--preview-file", str(preview)])
    assert rc == 1
    captured = capsys.readouterr()
    assert "failed to load preview artifact" in captured.err
    assert "Traceback" not in captured.err


# --- numeric option validation ---------------------------------------------


@pytest.mark.parametrize("command", ["run", "propose", "intent", "materialize", "draft", "preview"])
@pytest.mark.parametrize("option", [["--limit", "0"], ["--limit", "-1"], ["--pr", "0"], ["--pr", "-2"]])
def test_non_positive_limit_and_pr_rejected(cfg, command, option):
    with pytest.raises(SystemExit) as exc:
        main([command, str(cfg), *option])
    assert exc.value.code == 2


def test_positive_limit_still_accepted(cfg):
    # Parser-only check: running `mrclean run` would call `gh pr list`, which
    # needs an authenticated gh and network access that CI does not have.
    from mrclean.cli import build_parser

    args = build_parser().parse_args(["run", str(cfg), "--limit", "2"])
    assert args.limit == 2


def test_watch_rejects_negative_iterations_and_interval(cfg):
    for option in (["--iterations", "-1"], ["--interval", "-0.5"], ["--interval", "nan"]):
        with pytest.raises(SystemExit) as exc:
            main(["watch", str(cfg), *option])
        assert exc.value.code == 2


def test_watch_zero_iterations_means_unbounded_but_is_accepted_by_parser(cfg):
    # 0 is documented as "run until interrupted"; the parser must not reject it.
    from mrclean.cli import build_parser

    args = build_parser().parse_args(["watch", str(cfg), "--iterations", "0", "--interval", "0"])
    assert args.iterations == 0
    assert args.interval == 0.0
