"""Artefactos G6 content-addressed con inventario exacto y hashes
deterministas; manifests incompletos o fabricados se rechazan."""
from __future__ import annotations

import json
from pathlib import Path

from g5eval.errors import ProtocolViolation
from g5eval.v2_1.canonical import canonical_bytes, logical_hash, sha256_bytes

from . import protocol


def write_bundle(target: Path, artifacts: dict[str, object]) -> dict:
    """Escribe el bundle completo o nada; nombres fuera del inventario o
    inventario incompleto son rechazados antes de escribir."""
    names = set(artifacts)
    if names != set(protocol.RESULT_ARTIFACTS):
        raise ProtocolViolation("G6 bundle inventory mismatch")
    if target.exists():
        raise ProtocolViolation("G6 bundle already exists; overwrite prohibited")
    target.mkdir(parents=True)
    descriptors = []
    for name in sorted(artifacts):
        data = canonical_bytes(artifacts[name])
        digest = sha256_bytes(data)
        filename = f"{name}.{digest}.json"
        (target / filename).write_bytes(data)
        descriptors.append({"name": name, "path": filename,
                            "sha256": digest, "size": len(data)})
    core = {"schema_version": "g6.result_manifest.v1",
            "artifacts": descriptors, "overwrite": False}
    manifest = {**core, "manifest_logical_sha256": logical_hash(core)}
    (target / "manifest.json").write_bytes(canonical_bytes(manifest))
    return manifest


def verify_bundle(target: Path) -> dict:
    manifest_path = target / "manifest.json"
    if not manifest_path.is_file():
        raise ProtocolViolation("G6 bundle without manifest")
    data = manifest_path.read_bytes()
    manifest = json.loads(data)
    if canonical_bytes(manifest) != data:
        raise ProtocolViolation("G6 manifest is not canonical JSON")
    if set(manifest) != {"schema_version", "artifacts", "overwrite",
                         "manifest_logical_sha256"}:
        raise ProtocolViolation("G6 manifest fields mismatch")
    core = {key: manifest[key] for key in
            ("schema_version", "artifacts", "overwrite")}
    if logical_hash(core) != manifest["manifest_logical_sha256"]:
        raise ProtocolViolation("G6 manifest logical hash mismatch")
    names = [item["name"] for item in manifest["artifacts"]]
    if sorted(names) != sorted(protocol.RESULT_ARTIFACTS) or len(set(names)) != len(names):
        raise ProtocolViolation("G6 manifest inventory mismatch")
    for item in manifest["artifacts"]:
        path = target / item["path"]
        if not path.is_file():
            raise ProtocolViolation(f"G6 artifact missing: {item['name']}")
        data = path.read_bytes()
        if sha256_bytes(data) != item["sha256"] or len(data) != item["size"]:
            raise ProtocolViolation(f"G6 artifact hash mismatch: {item['name']}")
    extras = {p.name for p in target.iterdir() if p.name != "manifest.json"}
    if extras != {item["path"] for item in manifest["artifacts"]}:
        raise ProtocolViolation("G6 bundle contains undeclared files")
    return manifest
