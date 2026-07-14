"""Generate and verify SHA-256 manifests for frozen preregistrations.

The digest is computed over the exact bytes of the referenced file. Paths are
repository-relative and manifests use the conventional ``HASH  path`` format.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
MANIFEST_RE = re.compile(r"([0-9a-f]{64})  (.+)")


class ManifestError(ValueError):
    """Raised when a path or manifest is unsafe or malformed."""


def safe_relative_path(root: Path, raw: str, *, must_exist: bool) -> tuple[Path, str]:
    """Return an in-root path and its canonical POSIX representation."""
    if not raw or "\x00" in raw:
        raise ManifestError("path is empty or contains NUL")
    candidate = Path(raw)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ManifestError(f"path must be repository-relative without traversal: {raw}")
    root_resolved = root.resolve()
    resolved = (root_resolved / candidate).resolve(strict=False)
    try:
        relative = resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise ManifestError(f"path escapes repository root: {raw}") from exc
    if relative == Path("."):
        raise ManifestError("path must identify a file")
    if must_exist and not resolved.is_file():
        raise ManifestError(f"file does not exist: {relative.as_posix()}")
    return resolved, relative.as_posix()


def sha256_exact(path: Path) -> str:
    """Hash a file without text decoding or newline conversion."""
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def generate_manifest(root: Path, source: str, output: str) -> str:
    source_path, source_rel = safe_relative_path(root, source, must_exist=True)
    output_path, output_rel = safe_relative_path(root, output, must_exist=False)
    if source_path == output_path:
        raise ManifestError("source and manifest paths must differ")
    if not output_path.parent.is_dir():
        raise ManifestError(f"manifest parent does not exist: {Path(output_rel).parent.as_posix()}")
    digest = sha256_exact(source_path)
    try:
        with output_path.open("xb") as stream:
            stream.write(f"{digest}  {source_rel}\n".encode("ascii"))
    except FileExistsError as exc:
        raise ManifestError(
            f"manifest already exists and will not be overwritten: {output_rel}"
        ) from exc
    return digest


def parse_manifest(root: Path, manifest: str) -> tuple[str, Path, str]:
    manifest_path, _ = safe_relative_path(root, manifest, must_exist=True)
    try:
        text = manifest_path.read_bytes().decode("ascii")
    except UnicodeDecodeError as exc:
        raise ManifestError("manifest must be ASCII") from exc
    lines = text.splitlines()
    if len(lines) != 1:
        raise ManifestError("manifest must contain exactly one entry")
    match = MANIFEST_RE.fullmatch(lines[0])
    if not match:
        raise ManifestError("manifest must use: 64 lowercase hex chars, two spaces, relative path")
    expected, raw_path = match.groups()
    target_path, target_rel = safe_relative_path(root, raw_path, must_exist=True)
    if raw_path != target_rel:
        raise ManifestError(f"manifest path is not canonical POSIX form: {raw_path}")
    return expected, target_path, target_rel


def verify_manifest(root: Path, manifest: str) -> tuple[bool, str, str]:
    expected, target_path, target_rel = parse_manifest(root, manifest)
    actual = sha256_exact(target_path)
    return hmac.compare_digest(expected, actual), target_rel, actual


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    generate = subparsers.add_parser("generate", help="write a one-entry SHA-256 manifest")
    generate.add_argument("source", help="repository-relative file to hash")
    generate.add_argument("--output", required=True, help="repository-relative manifest path")
    verify = subparsers.add_parser("verify", help="verify a one-entry SHA-256 manifest")
    verify.add_argument("manifest", help="repository-relative manifest path")
    return parser


def main(argv: list[str] | None = None, *, root: Path = ROOT) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "generate":
            digest = generate_manifest(root, args.source, args.output)
            print(f"GENERATED {digest}  {Path(args.source).as_posix()}")
            return 0
        valid, target, actual = verify_manifest(root, args.manifest)
        if not valid:
            print(f"FAIL hash mismatch: {target}", file=sys.stderr)
            return 1
        print(f"PASS {actual}  {target}")
        return 0
    except (ManifestError, OSError) as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
