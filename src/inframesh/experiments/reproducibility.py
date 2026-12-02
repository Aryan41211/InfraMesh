"""Reproducibility metadata shared by experiment artefacts."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import platform
import subprocess
import sys
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .identity import ExperimentIdentity, merge_identity_into_provenance

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def _git(*args: str) -> str | None:
    """Return trimmed Git output, or None when the probe fails.

    An empty successful result is meaningful: ``git status --porcelain``
    returns no text for a clean checkout. It must not be confused with a
    failed or unavailable Git probe.
    """
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def _stable_hash(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def _package_versions(names: tuple[str, ...]) -> dict[str, str]:
    versions: dict[str, str] = {}
    for name in names:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = "not-installed"
    return versions


def current_git_sha() -> str | None:
    """Return the checked-out commit when available."""
    return _git("rev-parse", "HEAD") or None


def working_tree_dirty() -> bool | None:
    """Return whether tracked files have local modifications."""
    output = _git("status", "--porcelain", "--untracked-files=no")
    return None if output is None else bool(output)


def build_provenance(
    *,
    config: Any,
    inputs: dict[str, Any],
    environment: dict[str, str] | None = None,
    rerun_command: str | None = None,
    entry_point: str = "inframesh.experiments.power_water.cli:main",
    identity: ExperimentIdentity | dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build deterministic, inspectable provenance for an experiment run.

    ``config_hash`` covers the effective config and named input bundle. The
    Git SHA and dirty flag describe the checkout used to produce the artefact;
    they are not a substitute for pinning dependencies or publishing the
    exact source tree.

    When ``identity`` is provided, the experiment identity (benchmark ID,
    scenario ID, policy ID, timestamps, execution status, artifact hashes)
    is embedded under ``provenance["experiment_identity"]`` and its scalar
    fields are promoted to top-level provenance keys.
    """
    config_data = asdict(config) if is_dataclass(config) else config
    provenance = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "git_sha": current_git_sha(),
        "working_tree_dirty": working_tree_dirty(),
        "config_hash": _stable_hash(
            {
                "config": config_data,
                "inputs": inputs,
            }
        ),
        "rerun": {
            "command": rerun_command
            or (
                "python -m inframesh.experiments.power_water.cli "
                "--horizon-hours 48 --macro-step-minutes 60 "
                "--outage-hour 6 --repair-hour 30 --seed 42 "
                "--output outputs/power_water"
            ),
            "entry_point": entry_point,
        },
        "runtime": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "environment": environment or {},
            "packages": _package_versions(
                ("numpy", "scipy", "pandas", "pandapower", "wntr", "sqlalchemy")
            ),
        },
        "source_dataset_hashes": {},
    }

    if identity is not None:
        identity_obj = (
            identity
            if isinstance(identity, ExperimentIdentity)
            else ExperimentIdentity(**identity)
        )
        provenance = merge_identity_into_provenance(provenance, identity_obj)

    return provenance


def write_provenance(output_dir: str | Path, provenance: dict[str, Any]) -> Path:
    """Write provenance as a standalone artefact."""
    path = Path(output_dir) / "provenance.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(provenance, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return path


def write_dependency_lock_snapshot(output_dir: str | Path) -> Path | None:
    """Copy the active requirements lock file into the run artefact directory.

    Returns None when no lock file is available rather than inventing one.
    """
    for name in ("requirements.lock", "requirements.txt"):
        source = REPOSITORY_ROOT / name
        if source.is_file():
            destination = Path(output_dir) / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(source.read_bytes())
            return destination
    return None


def python_environment_snapshot() -> dict[str, str]:
    """Return selected Python environment variables that affect reproducibility."""
    keys = ("PYTHONHASHSEED", "INFRAMESH_DATABASE_URL")
    return {key: os.environ[key] for key in keys if key in os.environ}
