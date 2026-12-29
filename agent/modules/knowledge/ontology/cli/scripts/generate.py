#!/usr/bin/env python3
"""Generate ontology artifacts from the single machine-schema SSOT.

Artifacts are generated into a staging directory on the target filesystem and
then atomically replaced into their final locations, so an interrupted run can
never leave a half-written generated file in a final directory.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

from rdflib import Graph

AGENT_ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(AGENT_ROOT))
from modules.knowledge.ontology.engine.schema import apply_perspective, generate_artifacts, load_schema

SCHEMA_PATH = AGENT_ROOT / "modules/knowledge/ontology/model/schemas/schema.json"
ARTIFACTS = (
    AGENT_ROOT / "modules/knowledge/ontology/model/generated/vocabulary.ttl",
    AGENT_ROOT / "modules/knowledge/ontology/model/generated/shapes.ttl",
    AGENT_ROOT / "modules/knowledge/ontology/model/generated/profile.schema.json",
    AGENT_ROOT / "modules/knowledge/ontology/model/generated/capabilities.json",
)


def _header(source_hash: str, generator_version: str, build_id: str, perspective: str) -> str:
    return (
        f"# source-hash: {source_hash}\n"
        f"# generator-version: {generator_version}\n"
        f"# build-id: {build_id}\n"
        f"# perspective: {perspective}\n"
    )


def _write_sliced_shapes(shapes_path: Path, schema, perspective: str,
                         source_hash: str, generator_version: str, build_id: str) -> None:
    shapes = Graph().parse(shapes_path, format="turtle")
    apply_perspective(shapes, schema, perspective)
    body = shapes.serialize(format="turtle")
    header = _header(source_hash, generator_version, build_id, perspective)
    shapes_path.write_text(header + body, encoding="utf-8")


def _atomic_replace(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    os.replace(source, target)


def main(argv=None) -> int:
    schema = load_schema(SCHEMA_PATH)
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--perspective",
        choices=sorted(schema["classes"]["perspectives"]),
        default=None,
        help="只给该视角的 NodeShape 发 sh:targetClass（缺省全量）",
    )
    parser.add_argument("--json", action="store_true", help="输出稳定 JSON")
    args = parser.parse_args(argv)

    # Stage on the target filesystem so every final write is an atomic replace.
    with tempfile.TemporaryDirectory(prefix="ontology-generate-", dir=str(ARTIFACTS[0].parent.parent)) as stage:
        result = generate_artifacts(SCHEMA_PATH, Path(stage))
        if args.perspective:
            _write_sliced_shapes(
                result.files["shapes.ttl"],
                schema,
                args.perspective,
                result.source_hash,
                result.generator_version,
                result.build_id,
            )
        for target in ARTIFACTS:
            _atomic_replace(result.files[target.name], target)

    if args.json:
        from modules.knowledge.ontology.query.formatting import emit_json, make_envelope

        sys.stdout.write(emit_json(make_envelope(
            command="generate",
            status="OK",
            results=[{"path": target} for target in ARTIFACTS],
            coverage={"source_hash": result.source_hash, "build_id": result.build_id,
                      "perspective": args.perspective},
        )))
        return 0

    n_classes = len(schema["classes"]["types"])
    n_relations = len(schema["properties"]["relations"])
    n_shapes = len(schema["profiles"]["entity"]["hierarchy_fields"])
    scope_note = f"，targetClass 范围={args.perspective}" if args.perspective else "（全量）"
    print(f"[OK] vocabulary.ttl: {n_classes} classes, {n_relations} relations")
    print(f"[OK] shapes.ttl: {n_shapes} NodeShapes{scope_note}")
    print(f"[OK] profile.schema.json / capabilities.json: {ARTIFACTS[0].parent}")
    print(f"[OK] build_id: {result.build_id}")
    print(f"[OK] source_hash: {result.source_hash}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
