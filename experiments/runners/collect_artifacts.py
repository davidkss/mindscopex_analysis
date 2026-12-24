"""Local filesystem helpers for Colab experiment artifacts."""

from __future__ import annotations

import os
import shutil
import stat
import struct
import unicodedata
import zipfile
from pathlib import Path

EXCLUDED_SOURCE_DIRS = {
    ".git",
    ".venv",
    ".ruff_cache",
    ".pytest_cache",
    ".vscode",
    "__pycache__",
    "outputs",
    "results",
    "multirun",
    "wandb",
    "dist",
    "build",
}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".npy"}
EXCLUDED_SOURCE_FILES = {".env"}
NOTEBOOK_MAX_MEMBERS = 256


def make_source_archive(repo_root: Path, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        destination.unlink()

    root = repo_root.resolve()
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for current, dirs, files in os.walk(root):
            current_path = Path(current)
            dirs[:] = [name for name in dirs if name not in EXCLUDED_SOURCE_DIRS]
            for filename in files:
                if filename in EXCLUDED_SOURCE_FILES:
                    continue
                path = current_path / filename
                rel = path.relative_to(root)
                if any(part in EXCLUDED_SOURCE_DIRS for part in rel.parts):
                    continue
                if path.suffix in EXCLUDED_SUFFIXES:
                    continue
                archive.write(path, rel.as_posix())
    return destination


def unpack_archive(archive_path: Path, destination: Path) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    shutil.unpack_archive(str(archive_path), str(destination))
    return destination


def unpack_notebook_artifacts(archive_path: Path, destination: Path) -> Path:
    """Extract a bounded, flat Baseline result into a new private directory."""
    max_total = 80 * 1024 * 1024
    max_file = 64 * 1024 * 1024
    for path in (archive_path, *archive_path.parents, *destination.parents):
        if path.is_symlink():
            raise ValueError("Symlink in Notebook artifact path")
    if not archive_path.is_file() or archive_path.stat().st_size > max_total:
        raise ValueError("Invalid Notebook artifact archive size or type")
    # Reject oversized metadata before zipfile allocates its member objects.
    # A Baseline archive fits ZIP32, including its central directory.
    with archive_path.open("rb") as stream:
        stream.seek(max(0, archive_path.stat().st_size - 65_557))
        tail = stream.read(65_557)
    end = tail.rfind(b"PK\x05\x06")
    if end < 0 or len(tail) - end < 22:
        raise ValueError("Missing Notebook ZIP directory")
    _, disk, directory_disk, on_disk, count, directory_size, _, comment_size = struct.unpack_from(
        "<4s4H2IH", tail, end,
    )
    if (disk or directory_disk or count != on_disk or not 1 <= count <= NOTEBOOK_MAX_MEMBERS
            or directory_size > 1024 * 1024 or end + 22 + comment_size != len(tail)):
        raise ValueError("Notebook archive limits exceeded")
    with zipfile.ZipFile(archive_path) as archive:
        entries = archive.infolist()
        if len(entries) != count or sum(item.file_size for item in entries) > max_total:
            raise ValueError("Notebook archive limits exceeded")
        names = set()
        for item in entries:
            name = item.filename
            normalized = unicodedata.normalize("NFC", name).casefold()
            mode = stat.S_IFMT(item.external_attr >> 16)
            if (name in ("", ".", "..") or name != item.orig_filename
                    or "/" in name or "\\" in name or ":" in name
                    or any(ord(char) < 32 for char in name) or normalized in names
                    or item.is_dir() or mode not in (0, stat.S_IFREG)
                    or item.flag_bits & 1 or item.file_size > max_file):
                raise ValueError("Unsafe Notebook artifact member")
            names.add(normalized)
        destination.mkdir(mode=0o700)
        total = 0
        for item in entries:
            written = 0
            target = destination / item.filename
            with archive.open(item) as source, os.fdopen(
                os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "wb",
            ) as output:
                while chunk := source.read(1024 * 1024):
                    written += len(chunk)
                    total += len(chunk)
                    if written > min(item.file_size, max_file) or total > max_total:
                        raise ValueError("Notebook artifact exceeded advertised size")
                    output.write(chunk)
            if written != item.file_size:
                raise ValueError("Notebook artifact size mismatch")
    return destination
