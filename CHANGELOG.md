# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [0.4.0] - 2026-12-28

### Added

- Tests for BOM-prefixed configs and preview artifacts, clean CLI errors for missing, unreadable, or invalid configs and malformed preview artifacts, and numeric option validation (`tests/test_round4.py`).

### Fixed

- Config files that start with a UTF-8 byte-order mark (for example, saved by some Windows editors) now load correctly. Previously `validate`, `doctor`, and every other command rejected them with `Invalid statement (at line 1, column 1)`.
- Preview artifact JSON files that start with a UTF-8 byte-order mark now load in `mrclean apply --preview-file`.
- A missing config file, a config path that is a directory, an unreadable config, invalid TOML, or invalid config values now produce a one-line `error: ...` message and exit 1 on `plan`, `scan`, `watch`, `dispatch`, `assess`, `run`, `propose`, `intent`, `materialize`, `draft`, `preview`, and `apply`. Previously these printed a Python traceback.
- `mrclean apply --preview-file` reports a malformed preview artifact that is missing required fields (for example `{}`) as `failed to load preview artifact: missing required field ...` and exits 1, instead of a `KeyError` traceback.

### Changed

- `--limit` and `--pr` must be positive integers, `watch --iterations` must be zero or positive, and `watch --interval` must be a finite number >= 0. Invalid values are rejected by the argument parser with exit code 2.
- CI also tests Python 3.13 and caches pip downloads.

### Behavior changes

- `--limit 0`, negative `--limit`, and `--pr` values below 1 now exit 2 with an argument error. Previously `--limit 0` or a negative limit silently behaved like "no candidates".
- Negative `watch --iterations` now exits 2 (previously it stopped after the first poll), and negative or NaN `watch --interval` now exits 2.
- Config load failures exit 1 with a one-line error instead of an unhandled traceback (which exited 1 as well).

## [0.3.0] - 2026-12-28

### Added

- `mrclean --version` prints `mrclean 0.3.0`.
- `mrclean preview --force` allows `--output` to replace an existing preview artifact.
- Bash and zsh completion scripts now include the `doctor` and `completion` commands (and `preview --force`).

### Changed

- Package version is now `0.3.0` in `mrclean.__version__`, `pyproject.toml`, and the tracked package metadata, matching the v0.3.0 release (was `0.2.0`).
- `mrclean preview --output <path>` now refuses to overwrite an existing file and exits 1, leaving the file untouched, unless `--force` is passed. Previously it silently replaced the file.

## [0.2.0]

- `mrclean doctor` diagnostic subcommand with JSON and no-color output.
