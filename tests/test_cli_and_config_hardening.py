"""Edge-case tests for CLI exit codes, --no-color handling, config validation, and formatter behavior."""
from __future__ import annotations

import io
from pathlib import Path

import pytest

from mrclean.cli import main
from mrclean.config import MrCleanConfig, sample_config
from mrclean.terminal import TerminalFormatter


class TestConfigValidationHardening:
    def test_rejects_negative_temperature(self):
        text = sample_config().replace("temperature = 0.1", "temperature = -0.5", 1)
        with pytest.raises(ValueError, match="temperature"):
            MrCleanConfig.from_toml_text(text)

    def test_rejects_excessive_temperature(self):
        text = sample_config().replace("temperature = 0.1", "temperature = 2.5", 1)
        with pytest.raises(ValueError, match="temperature"):
            MrCleanConfig.from_toml_text(text)

    def test_rejects_non_positive_max_tokens(self):
        text = sample_config().replace("max_tokens = 4096", "max_tokens = 0", 1)
        with pytest.raises(ValueError, match="max_tokens"):
            MrCleanConfig.from_toml_text(text)

    def test_rejects_duplicate_repositories(self):
        text = sample_config() + """
[[repositories]]
name = "0ai-Cyberviser/Hancock"
base_branch = "main"
"""
        with pytest.raises(ValueError, match="duplicate repository"):
            MrCleanConfig.from_toml_text(text)

    def test_rejects_empty_signing_key_env_when_required(self):
        text = sample_config().replace(
            'artifact_signing_key_env = "MRCLEAN_ARTIFACT_SIGNING_KEY"',
            'artifact_signing_key_env = "   "',
        )
        with pytest.raises(ValueError, match="artifact_signing_key_env"):
            MrCleanConfig.from_toml_text(text)


class TestCLIEndToEndEdgeCases:
    def test_init_creates_nested_parent_dirs_and_respects_force(self, tmp_path, capsys):
        target = tmp_path / "nested" / "cfg" / "mrclean.toml"
        assert main(["init", str(target)]) == 0
        assert target.is_file()

        # Without --force, refuses overwrite with exit code 1
        assert main(["init", str(target)]) == 1
        assert "refusing to overwrite" in capsys.readouterr().err

        # With --force, succeeds
        assert main(["init", str(target), "--force"]) == 0

    def test_validate_honors_no_color_and_reports_invalid_config(self, tmp_path, capsys):
        cfg = tmp_path / "mrclean.toml"
        cfg.write_text(sample_config(), encoding="utf-8")

        assert main(["--no-color", "validate", str(cfg)]) == 0
        out = capsys.readouterr().out
        assert "\033[" not in out
        assert "Config valid" in out

        bad = tmp_path / "bad.toml"
        bad.write_text("[model]\nprovider = ''\n", encoding="utf-8")
        assert main(["--no-color", "validate", str(bad)]) == 1
        out_bad = capsys.readouterr().out
        assert "\033[" not in out_bad
        assert "Config validation failed" in out_bad

    def test_plan_unknown_repo_returns_exit_code_1(self, tmp_path, capsys):
        cfg = tmp_path / "mrclean.toml"
        cfg.write_text(sample_config(), encoding="utf-8")
        rc = main(["plan", str(cfg), "--repo", "nonexistent/repo", "--goal", "fix ci"])
        assert rc == 1
        assert "repository not found" in capsys.readouterr().err

    def test_completion_bash_and_zsh(self, capsys):
        assert main(["completion", "bash"]) == 0
        assert "mrclean" in capsys.readouterr().out

        assert main(["completion", "zsh"]) == 0
        assert "mrclean" in capsys.readouterr().out

    def test_apply_requires_execute_flag(self, tmp_path, capsys):
        cfg = tmp_path / "mrclean.toml"
        cfg.write_text(sample_config(), encoding="utf-8")
        assert main(["apply", str(cfg)]) == 1
        assert "--execute" in capsys.readouterr().err


class TestTerminalFormatterBehavior:
    def test_no_color_disables_ansi_sequences(self):
        buf = io.StringIO()
        fmt = TerminalFormatter(use_colors=False, output=buf)
        fmt.print_success("all good")
        fmt.print_error("something failed")
        text = buf.getvalue()
        assert "\033[" not in text
        assert "all good" in text
        assert "something failed" in text

    def test_colors_enabled_emits_ansi_sequences(self):
        buf = io.StringIO()
        fmt = TerminalFormatter(use_colors=True, output=buf)
        fmt.print_success("styled")
        assert "\033[" in buf.getvalue()
