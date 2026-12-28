from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest

from mrclean import __version__
from mrclean.cli import main
from mrclean.terminal import generate_bash_completion, generate_zsh_completion

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = StringIO(), StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = main(argv)
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


class Round3Tests(unittest.TestCase):
    def test_version_matches_release_and_pyproject(self) -> None:
        pyproject = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(__version__, "0.2.0")
        self.assertEqual(pyproject["project"]["version"], __version__)

    def test_version_flag(self) -> None:
        code, out, _ = _run(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "mrclean 0.2.0")

    def test_module_entrypoint_version(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-m", "mrclean", "--version"],
            capture_output=True,
            text=True,
            cwd=PROJECT_ROOT,
            check=False,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout.strip(), "mrclean 0.2.0")

    def test_preview_output_refuses_to_overwrite_existing_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            config_path = Path(tmpdir) / "mrclean.toml"
            config_path.write_text((PROJECT_ROOT / "mrclean.toml.example").read_text(encoding="utf-8"), encoding="utf-8")
            output_path = Path(tmpdir) / "reviewed-preview.json"
            output_path.write_text("keep me", encoding="utf-8")

            code, _, err = _run(["preview", str(config_path), "--output", str(output_path)])

            self.assertEqual(code, 1)
            self.assertIn("refusing to overwrite existing file", err)
            self.assertIn("--force", err)
            self.assertEqual(output_path.read_text(encoding="utf-8"), "keep me")

    def test_preview_force_flag_is_accepted_by_parser(self) -> None:
        from mrclean.cli import build_parser

        args = build_parser().parse_args(["preview", "mrclean.toml", "--output", "x.json", "--force"])
        self.assertTrue(args.force)
        args = build_parser().parse_args(["preview", "mrclean.toml"])
        self.assertFalse(args.force)

    def test_completions_include_doctor_and_completion_commands(self) -> None:
        bash = generate_bash_completion()
        commands_line = next(line for line in bash.splitlines() if line.strip().startswith("commands="))
        self.assertIn("doctor", commands_line)
        self.assertIn("completion", commands_line)
        self.assertIn("doctor)", bash)
        self.assertIn("--force", bash)

        zsh = generate_zsh_completion()
        self.assertIn("'doctor:", zsh)
        self.assertIn("'completion:", zsh)

    def test_bash_completion_is_valid_shell(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            script = Path(tmpdir) / "mrclean.bash"
            script.write_text(generate_bash_completion(), encoding="utf-8")
            proc = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
