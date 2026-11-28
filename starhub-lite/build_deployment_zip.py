#!/usr/bin/env python3
"""Build a code-only Mobicus production ZIP.

The archive intentionally excludes live data, credentials, local environments,
uploads, backups and runtime files. It is a deployment source package, not a
database backup.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

APP_ROOT = Path(__file__).resolve().parent
REPO_ROOT = APP_ROOT.parent
BASELINE = "ffd12cea76b61fbfa13b0bf07053f81bb78d4929"

EXCLUDED_DIRS = {
    ".git", ".venv", "venv", "__pycache__", "node_modules",
    "uploads", "backup", "backups", ".backups", "logs", "certs", "secrets", "dist", ".pytest_cache",
}
EXCLUDED_NAMES = {
    ".env", "memory.db", "app.log", "debug.log", ".DS_Store", "ui_browser_smoke.py",
}
EXCLUDED_SUFFIXES = {
    ".pyc", ".pyo", ".db", ".sqlite", ".sqlite3", ".log",
    ".pem", ".key", ".crt", ".p12", ".pfx", ".asc", ".gpg",
    ".token", ".secret", ".bak", ".backup", ".dump", ".tar", ".gz", ".tgz", ".zip",
}


def excluded(path: Path) -> bool:
    rel = path.relative_to(APP_ROOT)
    if any(part in EXCLUDED_DIRS for part in rel.parts[:-1]):
        return True
    if path.name in EXCLUDED_NAMES or path.name in {"id_rsa", "id_ed25519", "authorized_keys"}:
        return True
    if path.name.startswith(".env") and path.name != ".env.example":
        return True
    if path.suffix.lower() in EXCLUDED_SUFFIXES:
        return True
    if ".db-" in path.name or path.name.endswith(("-wal", "-shm")):
        return True
    return False


def git_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True
        ).strip()
    except Exception:
        return "source-archive"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--commit", default=os.environ.get("GITHUB_SHA") or git_commit())
    parser.add_argument("--branch", default=os.environ.get("GITHUB_REF_NAME", "local"))
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "dist")
    args = parser.parse_args()

    commit = args.commit.strip()
    if not commit or (commit != "source-archive" and any(ch not in "0123456789abcdefABCDEF-" for ch in commit)):
        parser.error("--commit must be a Git SHA or source-archive")
    args.output_dir.mkdir(parents=True, exist_ok=True)

    short = commit[:12] if commit != "source-archive" else "source"
    archive = args.output_dir / f"Mobicus-Production-{short}.zip"
    manifest = (
        "Mobicus production deployment source package\n"
        f"Commit: {commit}\n"
        f"Branch: {args.branch}\n"
        f"Production baseline: {BASELINE}\n"
        f"Built UTC: {datetime.now(timezone.utc).isoformat()}\n"
        "Package type: code-only; no live database, uploads, or secrets\n"
    )

    # Build from Git-tracked files only. A recursive filesystem walk could
    # accidentally package an untracked .env, local config, or operator backup.
    try:
        tracked = subprocess.check_output(
            ["git", "ls-files", "-z", "--", "starhub-lite"],
            cwd=REPO_ROOT,
        )
    except Exception as exc:
        raise SystemExit(
            "Refusing to build without a Git checkout; use the CI package artifact."
        ) from exc

    source_paths: list[Path] = []
    for raw_path in tracked.split(b"\\0"):
        if not raw_path:
            continue
        path = REPO_ROOT / Path(os.fsdecode(raw_path))
        if not path.is_file() or path.is_symlink() or excluded(path):
            continue
        try:
            path.resolve(strict=True).relative_to(APP_ROOT.resolve())
        except (OSError, ValueError):
            continue
        source_paths.append(path)
    source_paths.sort(key=lambda item: item.as_posix())

    with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=9) as zf:
        for path in source_paths:
            arcname = Path("starhub-lite") / path.relative_to(APP_ROOT)
            zf.write(path, arcname.as_posix())
        zf.writestr("DEPLOYMENT-MANIFEST.txt", manifest)

    required = {
        "starhub-lite/app.py",
        "starhub-lite/selftest.py",
        "starhub-lite/requirements.txt",
        "starhub-lite/static/app.html",
        "starhub-lite/static/mio-ios.css",
        "starhub-lite/static/manifest.webmanifest",
        "starhub-lite/MOBICUS-DEPLOYMENT-PACKAGE.md",
    }
    with ZipFile(archive, "r") as zf:
        names = set(zf.namelist())
    missing = sorted(required - names)
    unsafe = sorted(
        name for name in names
        if name.startswith("starhub-lite/")
        and excluded(APP_ROOT / Path(name).relative_to("starhub-lite"))
    )
    if missing or unsafe:
        archive.unlink(missing_ok=True)
        raise SystemExit(f"Unsafe or incomplete package; missing={missing}, excluded={unsafe}")

    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum = archive.with_suffix(archive.suffix + ".sha256")
    checksum.write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    print(f"PACKAGE={archive}")
    print(f"SHA256={digest}")
    print(f"FILES={len(source_paths)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
