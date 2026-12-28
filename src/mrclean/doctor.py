from __future__ import annotations

from dataclasses import dataclass, field
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

from .config import MrCleanConfig

MIN_PYTHON = (3, 11)
OPTIONAL_SDKS: tuple[str, ...] = ("openai", "anthropic", "httpx", "rich")


@dataclass(slots=True)
class DoctorCheck:
    name: str
    status: str  # "ok" | "warn" | "fail" | "skip"
    required: bool
    detail: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "name": self.name,
            "status": self.status,
            "required": self.required,
            "detail": self.detail,
        }
        if self.metadata:
            payload["metadata"] = self.metadata
        return payload


@dataclass(slots=True)
class DoctorReport:
    healthy: bool
    checks: tuple[DoctorCheck, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "healthy": self.healthy,
            "summary": {
                "total": len(self.checks),
                "ok": sum(1 for c in self.checks if c.status == "ok"),
                "warn": sum(1 for c in self.checks if c.status == "warn"),
                "fail": sum(1 for c in self.checks if c.status == "fail"),
                "skip": sum(1 for c in self.checks if c.status == "skip"),
            },
            "checks": [c.to_dict() for c in self.checks],
        }


def _check_python_version() -> DoctorCheck:
    ver = sys.version_info[:3]
    ok = ver[:2] >= MIN_PYTHON
    ver_str = f"{ver[0]}.{ver[1]}.{ver[2]}"
    min_str = f"{MIN_PYTHON[0]}.{MIN_PYTHON[1]}"
    return DoctorCheck(
        name="python",
        status="ok" if ok else "fail",
        required=True,
        detail=f"Python {ver_str} (requires >={min_str})",
        metadata={"version": ver_str, "minimum": min_str},
    )


def _check_git_repo(repo_name: str, local_path: str) -> DoctorCheck:
    path = Path(local_path)
    if not path.exists():
        return DoctorCheck(
            name=f"repo:{repo_name}",
            status="fail",
            required=True,
            detail=f"local_path does not exist: {local_path}",
            metadata={"path": str(path), "exists": False, "is_git_repo": False, "clean": None},
        )
    if not path.is_dir():
        return DoctorCheck(
            name=f"repo:{repo_name}",
            status="fail",
            required=True,
            detail=f"local_path is not a directory: {local_path}",
            metadata={"path": str(path), "exists": True, "is_git_repo": False, "clean": None},
        )

    git_bin = shutil.which("git")
    if not git_bin:
        has_dot_git = (path / ".git").exists()
        return DoctorCheck(
            name=f"repo:{repo_name}",
            status="ok" if has_dot_git else "fail",
            required=True,
            detail=f"git CLI unavailable; .git {'present' if has_dot_git else 'missing'} at {local_path}",
            metadata={"path": str(path), "exists": True, "is_git_repo": has_dot_git, "clean": None},
        )

    probe = subprocess.run(
        [git_bin, "-C", str(path), "rev-parse", "--is-inside-work-tree"],
        capture_output=True,
        text=True,
        check=False,
    )
    if probe.returncode != 0 or probe.stdout.strip().lower() != "true":
        return DoctorCheck(
            name=f"repo:{repo_name}",
            status="fail",
            required=True,
            detail=f"directory is not a git repository: {local_path}",
            metadata={"path": str(path), "exists": True, "is_git_repo": False, "clean": None},
        )

    status_proc = subprocess.run(
        [git_bin, "-C", str(path), "status", "--porcelain"],
        capture_output=True,
        text=True,
        check=False,
    )
    dirty_lines = [line for line in status_proc.stdout.splitlines() if line.strip()]
    is_clean = status_proc.returncode == 0 and len(dirty_lines) == 0
    return DoctorCheck(
        name=f"repo:{repo_name}",
        status="ok" if is_clean else "warn",
        required=True,
        detail=(
            f"git repository clean at {local_path}"
            if is_clean
            else f"git repository has {len(dirty_lines)} uncommitted change(s) at {local_path}"
        ),
        metadata={
            "path": str(path),
            "exists": True,
            "is_git_repo": True,
            "clean": is_clean,
            "dirty_entries": len(dirty_lines),
        },
    )


def run_doctor(config_path: Path | None = None) -> DoctorReport:
    checks: list[DoctorCheck] = [_check_python_version()]

    # Check git CLI availability (optional for pure config usage, helpful warning)
    git_bin = shutil.which("git")
    checks.append(
        DoctorCheck(
            name="tool:git",
            status="ok" if git_bin else "warn",
            required=False,
            detail=f"git found at {git_bin}" if git_bin else "git not found on PATH",
            metadata={"available": git_bin is not None, "path": git_bin},
        )
    )

    # Config check
    resolved_config: Path | None = config_path
    explicit = config_path is not None
    if resolved_config is None:
        default_cfg = Path("mrclean.toml")
        if default_cfg.exists():
            resolved_config = default_cfg

    loaded_config: MrCleanConfig | None = None
    if resolved_config is None:
        checks.append(
            DoctorCheck(
                name="config",
                status="skip",
                required=False,
                detail="No config file specified and ./mrclean.toml not found",
            )
        )
    elif not resolved_config.exists():
        checks.append(
            DoctorCheck(
                name="config",
                status="fail",
                required=explicit,
                detail=f"Config file not found: {resolved_config}",
                metadata={"path": str(resolved_config)},
            )
        )
    else:
        try:
            loaded_config = MrCleanConfig.from_toml(resolved_config)
            checks.append(
                DoctorCheck(
                    name="config",
                    status="ok",
                    required=True,
                    detail=(
                        f"Valid config '{loaded_config.name}' "
                        f"({len(loaded_config.repositories)} repo(s), dry_run={loaded_config.policy.dry_run})"
                    ),
                    metadata={
                        "path": str(resolved_config),
                        "repositories": len(loaded_config.repositories),
                        "dry_run": loaded_config.policy.dry_run,
                    },
                )
            )
        except Exception as exc:
            checks.append(
                DoctorCheck(
                    name="config",
                    status="fail",
                    required=True,
                    detail=f"Invalid config {resolved_config}: {exc}",
                    metadata={"path": str(resolved_config)},
                )
            )

    # Repository local_path checks
    if loaded_config is not None:
        for repo in loaded_config.repositories:
            if repo.local_path:
                checks.append(_check_git_repo(repo.name, repo.local_path))
            else:
                checks.append(
                    DoctorCheck(
                        name=f"repo:{repo.name}",
                        status="skip",
                        required=False,
                        detail="No local_path configured",
                    )
                )

    # Optional SDK availability
    available_sdks = {sdk: importlib.util.find_spec(sdk) is not None for sdk in OPTIONAL_SDKS}
    installed = [sdk for sdk, present in available_sdks.items() if present]
    checks.append(
        DoctorCheck(
            name="optional-sdks",
            status="ok",
            required=False,
            detail=(
                f"Installed optional SDKs: {', '.join(installed)}"
                if installed
                else "No optional SDKs installed (stdlib-only mode active)"
            ),
            metadata={"sdks": available_sdks},
        )
    )

    healthy = not any(c.required and c.status == "fail" for c in checks)
    return DoctorReport(healthy=healthy, checks=tuple(checks))


def format_doctor_report(report: DoctorReport, *, use_color: bool = True) -> str:
    colors = {
        "ok": "[32m",
        "warn": "[33m",
        "fail": "[31m",
        "skip": "[36m",
    }
    reset = "[0m"
    lines: list[str] = []
    for check in report.checks:
        tag = f"[{check.status.upper()}]"
        if use_color and check.status in colors:
            tag = f"{colors[check.status]}{tag}{reset}"
        lines.append(f"{tag} {check.name}: {check.detail}")
    overall = "HEALTHY" if report.healthy else "UNHEALTHY"
    if use_color:
        overall = f"{colors['ok' if report.healthy else 'fail']}{overall}{reset}"
    lines.append(f"Overall: {overall}")
    return "\n".join(lines)
