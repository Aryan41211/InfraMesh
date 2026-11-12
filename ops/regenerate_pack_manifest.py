"""Regenerate ``pack_manifest.json`` for the tracked Markdown pack.

The manifest enumerates only files tracked by git, so generated trees
(``frontend/node_modules``, ``frontend/dist``, virtual environments) are
excluded by construction. Each entry records the LF-normalized byte length,
the SHA-256 of the LF-normalized content and a word count.

The script also performs the checks it reports: UTF-8 decoding, absence of
invalid control characters and existence of relative Markdown link targets.

Run from anywhere in the repository:

    python ops/regenerate_pack_manifest.py
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import date
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "pack_manifest.json"
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def tracked_markdown() -> list[str]:
    """Return sorted repository-relative paths of git-tracked Markdown files."""
    result = subprocess.run(
        ["git", "ls-files", "*.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return sorted(
        {line.strip().replace("\\", "/") for line in result.stdout.splitlines() if line.strip()}
    )


def check_links(rel_path: str, text: str) -> tuple[int, list[str]]:
    """Check relative Markdown link targets; return (checked, missing)."""
    checked = 0
    missing: list[str] = []
    base = (ROOT / rel_path).parent
    for raw_target in LINK_RE.findall(text):
        target = raw_target.split(" ", 1)[0].strip()
        if not target or target.startswith(("#", "http://", "https://", "mailto:")):
            continue
        target = unquote(target.split("#", 1)[0].split("?", 1)[0])
        if not target:
            continue
        checked += 1
        resolved = (ROOT / target.lstrip("/")) if target.startswith("/") else (base / target)
        if not resolved.exists():
            missing.append(target)
    return checked, missing


def main() -> int:
    files: list[dict[str, object]] = []
    decode_failures: list[str] = []
    control_failures: list[str] = []
    links_checked = 0
    missing_links: dict[str, list[str]] = {}

    for rel_path in tracked_markdown():
        raw = (ROOT / rel_path).read_bytes()
        normalized = raw.replace(b"\r\n", b"\n")
        try:
            text = normalized.decode("utf-8")
        except UnicodeDecodeError:
            decode_failures.append(rel_path)
            text = normalized.decode("utf-8", errors="replace")

        if CONTROL_RE.search(text):
            control_failures.append(rel_path)

        checked, missing = check_links(rel_path, text)
        links_checked += checked
        if missing:
            missing_links[rel_path] = missing

        files.append(
            {
                "path": rel_path,
                "bytes": len(normalized),
                "sha256": hashlib.sha256(normalized).hexdigest(),
                "words": len(text.split()),
            }
        )

    manifest = {
        "pack_name": "InfraMesh Audited Project Context Pack",
        "revision_date": date.today().isoformat(),
        "manifest_version": 1,
        "file_count": len(files),
        "markdown_file_count": len(files),
        "checksum_algorithm": "SHA-256",
        "checksums_cover": (
            "All git-tracked Markdown files over LF-normalized content; this "
            "manifest is excluded from its own checksum list."
        ),
        "verification": {
            "utf8_decode": "passed" if not decode_failures else "failed",
            "invalid_control_characters": (
                "none" if not control_failures else f"found in {len(control_failures)} file(s)"
            ),
            "relative_markdown_links": (
                f"passed ({links_checked} checked)"
                if not missing_links
                else f"missing targets in {len(missing_links)} file(s)"
            ),
            "regenerate_with": "python ops/regenerate_pack_manifest.py",
        },
        "files": files,
    }

    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {MANIFEST.name}: {len(files)} Markdown files, {links_checked} links checked")

    if decode_failures:
        print("UTF-8 decode failures:", *decode_failures, sep="\n  ")
    if control_failures:
        print("Invalid control characters:", *control_failures, sep="\n  ")
    for rel_path, missing in missing_links.items():
        print(f"Missing link targets in {rel_path}:", *missing, sep="\n  ")

    return 0 if not (decode_failures or control_failures or missing_links) else 1


if __name__ == "__main__":
    raise SystemExit(main())
