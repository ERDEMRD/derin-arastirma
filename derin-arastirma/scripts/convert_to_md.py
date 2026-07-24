#!/usr/bin/env python3
"""Convert supported local files to cached Markdown without installing packages.

Usage:
    python convert_to_md.py PATH [PATH ...] [--force] [--out-dir DIR]

The script prints one Markdown path per input file. It exits with code 2 when
MarkItDown is unavailable so the calling agent can use a format-specific skill.
"""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import sys
import tempfile


SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".doc",
    ".pptx",
    ".ppt",
    ".xlsx",
    ".xls",
    ".html",
    ".htm",
    ".csv",
    ".tsv",
    ".json",
    ".xml",
    ".txt",
    ".md",
}
CACHE_DIRNAME = "_md_cache"
FALLBACK_CACHE_DIR = Path(tempfile.gettempdir()) / "derin-arastirma-md-cache"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--out-dir", type=Path)
    return parser.parse_args()


def collect_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            for candidate in path.rglob("*"):
                if (
                    candidate.is_file()
                    and CACHE_DIRNAME not in candidate.parts
                    and candidate.suffix.lower() in SUPPORTED_EXTENSIONS
                ):
                    files.append(candidate)
        elif path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
            files.append(path)
        elif path.exists():
            print(f"[uyarı] Desteklenmeyen biçim: {path}", file=sys.stderr)
        else:
            print(f"[uyarı] Bulunamadı: {path}", file=sys.stderr)
    return sorted({path.resolve() for path in files})


def writable_directory(preferred: Path) -> Path:
    try:
        preferred.mkdir(parents=True, exist_ok=True)
        probe = preferred / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return preferred
    except OSError:
        FALLBACK_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        return FALLBACK_CACHE_DIR


def output_path(source: Path, requested: Path | None) -> Path:
    cache_dir = writable_directory(
        requested if requested else source.parent / CACHE_DIRNAME
    )
    digest = hashlib.sha256(str(source).encode("utf-8")).hexdigest()[:10]
    return cache_dir / f"{source.stem}.{digest}.md"


def current(source: Path, target: Path, force: bool) -> bool:
    return not force and target.exists() and target.stat().st_mtime >= source.stat().st_mtime


def plain_text(source: Path) -> str | None:
    if source.suffix.lower() not in {".md", ".txt", ".csv", ".tsv", ".json", ".xml"}:
        return None
    try:
        return source.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return source.read_text(encoding="utf-8", errors="replace")


def convert(source: Path, target: Path, converter: object | None) -> None:
    text = plain_text(source)
    if text is None:
        if converter is None:
            raise RuntimeError("MarkItDown gerekli")
        result = converter.convert(str(source))
        text = result.text_content or ""
    header = f"<!-- kaynak: {source} -->\n\n"
    target.write_text(header + text, encoding="utf-8")


def main() -> int:
    args = parse_args()
    files = collect_files(args.paths)
    if not files:
        print("[bilgi] İşlenecek desteklenen dosya bulunamadı.", file=sys.stderr)
        return 0

    needs_markitdown = any(
        path.suffix.lower() not in {".md", ".txt", ".csv", ".tsv", ".json", ".xml"}
        for path in files
    )
    converter = None
    if needs_markitdown:
        try:
            from markitdown import MarkItDown

            converter = MarkItDown()
        except ImportError:
            print(
                "[hata] MarkItDown kurulu değil. Paket yüklemek yerine ilgili dosya "
                "formatı skill'ini kullanın veya kullanıcı onayıyla MarkItDown kurun.",
                file=sys.stderr,
            )
            return 2

    converted = 0
    cached = 0
    failures = 0
    for source in files:
        target = output_path(source, args.out_dir)
        if current(source, target, args.force):
            print(target)
            cached += 1
            continue
        try:
            convert(source, target, converter)
            print(target)
            converted += 1
        except Exception as error:
            failures += 1
            print(f"[hata] {source}: {error}", file=sys.stderr)

    print(
        f"[özet] {converted} dönüştürüldü, {cached} önbellekten, "
        f"{failures} başarısız.",
        file=sys.stderr,
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
