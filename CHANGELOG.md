# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- `mrclean --version` prints `mrclean 0.2.0`.
- `mrclean preview --force` allows `--output` to replace an existing preview artifact.
- Bash and zsh completion scripts now include the `doctor` and `completion` commands (and `preview --force`).

### Changed

- Package version is now `0.2.0` in `mrclean.__version__`, `pyproject.toml`, and the tracked package metadata, matching the v0.2.0 release (was `0.1.0`).
- `mrclean preview --output <path>` now refuses to overwrite an existing file and exits 1, leaving the file untouched, unless `--force` is passed. Previously it silently replaced the file.

## [0.2.0]

- `mrclean doctor` diagnostic subcommand with JSON and no-color output.
