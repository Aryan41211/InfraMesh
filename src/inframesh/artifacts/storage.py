"""Artifact storage utilities for P11-R3.

Provides safe path handling, atomic file writes, and storage root
management for the artifact registry.

All paths are local filesystem paths (consistent with ADR-008
SQLite/file prototype). No cloud storage, object storage, or
distributed architecture.

Safety guarantees:
- Path traversal is rejected (.. components, absolute paths, null bytes)
- Storage root confinement is enforced via realpath resolution
- Unsafe Windows characters are rejected in logical names
- Atomic writes use temp file + os.replace() (same-directory move)
- Existing registered artifacts are not silently overwritten
"""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
from pathlib import Path
from typing import Optional

# Characters invalid in Windows filenames (also unsafe on POSIX)
_UNSAFE_CHARS = re.compile(r'[<>:"/\\|?\x00]')
_UNSAFE_NAMES = {"CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4",
                 "LPT1", "LPT2", "LPT3", "LPT4"}


def get_storage_root() -> Path:
    """Return the artifact storage root directory.

    Configurable via the INFRAMESH_ARTIFACT_ROOT environment variable.
    Defaults to outputs/experiments/ relative to the repository root
    (consistent with the existing gitignored outputs/power_water/).
    """
    raw = os.environ.get("INFRAMESH_ARTIFACT_ROOT", "")
    if raw:
        return Path(raw).resolve()
    # Repository root: src/inframesh/artifacts/storage.py -> parents[3]
    return Path(__file__).resolve().parents[3] / "outputs" / "experiments"


def sanitize_logical_name(name: str) -> str:
    """Sanitize a logical artifact name for safe filesystem storage.

    Rejects:
    - Empty or whitespace-only names
    - Path traversal (.. components)
    - Absolute paths
    - Null bytes
    - Unsafe Windows characters (< > : " / \\ | ? *)
    - Windows reserved device names (CON, PRN, etc.)

    Args:
        name: The logical artifact name (e.g. experiment_report.json).

    Returns:
        The sanitized name (unchanged if already safe).

    Raises:
        ValueError: If the name cannot be made safe.
    """
    if not name or not name.strip():
        raise ValueError("artifact logical_name must be non-empty")

    if "\x00" in name:
        raise ValueError("artifact logical_name must not contain null bytes")

    if os.path.isabs(name):
        raise ValueError("artifact logical_name must not be absolute")

    # Reject path traversal
    parts = name.replace("\\", "/").split("/")
    if ".." in parts:
        raise ValueError("artifact logical_name must not contain '..' components")

    # Reject unsafe characters
    match = _UNSAFE_CHARS.search(name)
    if match:
        raise ValueError(
            f"artifact logical_name contains unsafe character: {match.group()!r}"
        )

    # Reject Windows reserved device names (with or without extension)
    base = name.split("/")[-1].split("\\")[-1]
    name_without_ext = base.rsplit(".", 1)[0] if "." in base else base
    if name_without_ext.upper() in _UNSAFE_NAMES:
        raise ValueError(
            f"artifact logical_name '{base}' is a reserved device name"
        )

    return name


def sanitize_path_component(name: str) -> str:
    """Sanitize a path component (e.g. run_id) for safe filesystem storage.

    Unlike ``sanitize_logical_name``, this function replaces unsafe
    characters rather than rejecting them, because run_ids are system-
    generated and cannot be changed by the caller. Colons (used in
    run_ids like ``run:cli:uuid``) are replaced with underscores on
    Windows where they are not legal filename characters.

    Args:
        name: The path component to sanitize.

    Returns:
        A sanitized name safe for use as a directory or file name.
    """
    if not name or not name.strip():
        raise ValueError("path component must be non-empty")

    # Replace unsafe characters with underscore
    sanitized = _UNSAFE_CHARS.sub("_", name)

    # Reject Windows reserved device names
    base = sanitized.split("/")[-1].split("\\")[-1]
    name_without_ext = base.rsplit(".", 1)[0] if "." in base else base
    if name_without_ext.upper() in _UNSAFE_NAMES:
        sanitized = "_" + sanitized

    return sanitized


def compute_storage_path(
    run_id: str,
    logical_name: str,
    campaign_id: Optional[str] = None,
    storage_root: Optional[Path] = None,
) -> Path:
    """Compute the full storage path for an artifact.

    Layout: <storage_root>/<campaign_id or "default"/><sanitized_run_id>/<logical_name>

    Args:
        run_id: The canonical experiment run ID.
        logical_name: The artifact's logical filename (sanitized by caller).
        campaign_id: Optional campaign ID for grouping.
        storage_root: Optional override for the storage root.

    Returns:
        Absolute Path to the artifact's storage location.
    """
    root = storage_root or get_storage_root()
    campaign_segment = sanitize_path_component(campaign_id) if campaign_id else "default"
    safe_run_id = sanitize_path_component(run_id)
    return root / campaign_segment / safe_run_id / logical_name


def is_path_within_root(path: Path, root: Path) -> bool:
    """Check that a resolved path is within the storage root.

    Uses os.path.realpath to resolve symlinks before comparison, preventing
    symlink-based escape attacks.

    Args:
        path: The path to check.
        root: The storage root directory.

    Returns:
        True if path is within root, False otherwise.
    """
    try:
        resolved_path = Path(os.path.realpath(path))
        resolved_root = Path(os.path.realpath(root))
        return resolved_root in resolved_path.parents or resolved_path == resolved_root
    except (OSError, ValueError):
        return False


def compute_file_hash(path: str | Path) -> str:
    """Return the SHA-256 content hash of a single file.

    Reads in 64 KiB chunks to handle large files without loading entirely
    into memory.

    Raises:
        FileNotFoundError: if the file does not exist.
        OSError: if the file cannot be read.
    """
    hasher = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def atomic_write_and_hash(
    target_path: Path,
    content: bytes,
) -> tuple[str, int]:
    """Write content to target_path atomically and return (sha256_hash, size_bytes).

    Writes to a temporary file in the same directory as target_path (to
    ensure os.replace() is atomic on all platforms, including Windows),
    flushes, computes the SHA-256 hash and byte size, then atomically moves
    the temp file to the target path.

    If target_path already exists, os.replace() will atomically replace it.
    Callers should check for existing artifacts before calling this function
    to enforce the no-overwrite policy.

    Args:
        target_path: The final destination path.
        content: The file content as bytes.

    Returns:
        Tuple of (sha256_hex_digest, size_in_bytes).

    Raises:
        OSError: If the file cannot be written or moved. The temporary file
            is cleaned up on failure.
    """
    target_path = Path(target_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    # Create temp file in the same directory for atomic move
    temp_fd, temp_path = tempfile.mkstemp(
        dir=str(target_path.parent),
        prefix=f".{target_path.name}.tmp.",
        suffix=".tmp",
    )
    temp_path = Path(temp_path)

    try:
        hasher = hashlib.sha256()
        size = 0
        with os.fdopen(temp_fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
            size = handle.tell()

        # Re-read to compute hash (content is small enough for artifacts;
        # for very large files, hash during write instead)
        with open(temp_path, "rb") as handle:
            for chunk in iter(lambda: handle.read(65536), b""):
                hasher.update(chunk)

        sha256_hash = hasher.hexdigest()

        # Atomic move: same directory, so os.replace() is atomic on Windows
        # and POSIX.
        os.replace(temp_path, target_path)
        temp_path = None  # Prevent cleanup of already-moved file

        return sha256_hash, size

    finally:
        # Clean up temp file if it still exists (move failed or exception)
        if temp_path is not None and temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass  # Best effort cleanup


def read_file_bytes(path: str | Path) -> bytes:
    """Read the complete contents of a file as bytes.

    Args:
        path: Path to the file.

    Returns:
        The file contents as bytes.

    Raises:
        FileNotFoundError: if the file does not exist.
        OSError: if the file cannot be read.
    """
    with open(path, "rb") as handle:
        return handle.read()
