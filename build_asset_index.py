#!/usr/bin/env python3
"""Build a searchable index for the local SimReady asset tree."""

from __future__ import annotations

import json
import os
import sys
from argparse import ArgumentParser
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

try:
    from apps.openStoryboard.backend.core.asset_domain import build_file_physical_profile
except Exception:  # pragma: no cover - optional namespace import
    build_file_physical_profile = None


ROOT = Path(__file__).resolve().parent
ASSETS_ROOT = ROOT / os.environ.get("ASSET_ATLAS_ASSETS_DIR", "assets")
OUTPUT = ROOT / os.environ.get("ASSET_ATLAS_OUTPUT", "asset-index.json")
COPY_ROOT = os.environ.get("ASSET_ATLAS_COPY_ROOT", "/opt/ai/simready").rstrip("/")
ASSET_BASE_URL = os.environ.get("ASSET_ATLAS_ASSET_BASE_URL", "").strip()
EXCLUDED_DIRS = {
    ".git",
    ".agents",
    ".claude",
    ".codex",
    ".github",
    "__pycache__",
}
MODEL_EXTENSIONS = {
    ".usd",
    ".usda",
    ".usdc",
    ".obj",
    ".fbx",
    ".glb",
    ".gltf",
    ".stl",
    ".dae",
    ".blend",
    ".blend1",
    ".psd",
    ".spp",
}
IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".tif",
    ".tiff",
    ".bmp",
    ".tga",
    ".dds",
    ".hdr",
    ".exr",
}
DOCUMENT_EXTENSIONS = {".md", ".txt", ".pdf", ".rst"}
CODE_EXTENSIONS = {
    ".py",
    ".lua",
    ".toml",
    ".yaml",
    ".yml",
    ".sh",
    ".bat",
}
ARCHIVE_EXTENSIONS = {".zip", ".z01", ".aria2", ".7z", ".tar", ".gz"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv"}


def project_relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def ensure_project_path(path: Path, label: str) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} must stay inside {ROOT}") from exc
    return resolved


def iter_files(root: Path) -> list[Path]:
    if not root.exists():
        return []

    files = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative_parts = path.resolve().relative_to(ROOT.resolve()).parts
        if any(part in EXCLUDED_DIRS for part in relative_parts):
            continue
        files.append(path)
    return files


def relative_path(path: Path) -> str:
    return project_relative(path)


def classify(path: Path) -> tuple[str, str, str, str]:
    rel = path.relative_to(ROOT)
    parts = rel.parts
    suffix = path.suffix.lower()
    is_thumbnail = ".thumbs" in parts

    if parts[:2] == ("assets", "PhysicalAI-SimReady-Materials"):
        source = "材料库"
        if "Materials" in parts:
            material_index = parts.index("Materials")
            category = parts[material_index + 1] if len(parts) > material_index + 1 else "材料库"
            group = "材质"
        else:
            category = "发布文件"
            group = "材料库文件"
    elif parts[:2] == ("assets", "simready-foundation"):
        source = "Foundation"
        if "common_assets" in parts:
            common_index = parts.index("common_assets")
            category = parts[common_index + 1] if len(parts) > common_index + 1 else "示例资产"
            group = "示例资产"
        elif "packaging" in parts:
            category = "packaging"
            group = "示例包"
        elif "sr_specs" in parts:
            category = "sr_specs"
            group = "规范"
        elif "scripts" in parts:
            category = "scripts"
            group = "工具"
        elif "source" in parts:
            category = "source"
            group = "工具"
        else:
            category = parts[2] if len(parts) > 2 else "Foundation"
            group = "Foundation"
    else:
        source = "项目"
        category = "项目文件"
        group = "项目文件"

    if is_thumbnail:
        kind = "缩略图"
    elif parts[:3] == ("assets", "PhysicalAI-SimReady-Materials", "Materials") and suffix in {".usda", ".usd", ".usdc"}:
        kind = "材质"
    elif suffix in MODEL_EXTENSIONS:
        kind = "模型"
    elif suffix in IMAGE_EXTENSIONS:
        kind = "图片/纹理"
    elif suffix in VIDEO_EXTENSIONS:
        kind = "视频"
    elif suffix == ".mdl":
        kind = "材质着色器"
    elif suffix in DOCUMENT_EXTENSIONS:
        kind = "文档"
    elif suffix in CODE_EXTENSIONS:
        kind = "代码/配置"
    elif suffix == ".json":
        kind = "元数据"
    elif suffix in ARCHIVE_EXTENSIONS:
        kind = "压缩包"
    else:
        kind = "其他"

    if is_thumbnail:
        role = "thumbnail"
    elif kind in {"模型", "材质", "视频"}:
        role = "primary"
    else:
        role = "supporting"

    return source, group, category, kind, role


def build_thumbnail_map(files: list[Path]) -> dict[str, Path]:
    thumbnails = {}
    for path in files:
        if path.suffix.lower() != ".png" or ".thumbs" not in path.parts:
            continue
        name_without_png = path.name[:-4]
        thumbnails[name_without_png] = path
    return thumbnails


def find_thumbnail(path: Path, thumbnail_map: dict[str, Path]) -> str | None:
    candidates = [path.name, path.stem]
    for candidate in candidates:
        thumbnail = thumbnail_map.get(candidate)
        if thumbnail:
            return relative_path(thumbnail)
    return None


def build_index(
    assets_root: Path = ASSETS_ROOT,
    output: Path = OUTPUT,
    copy_root: str = COPY_ROOT,
    asset_base_url: str = ASSET_BASE_URL,
) -> dict:
    assets_root = ensure_project_path(assets_root, "assets_root")
    output = ensure_project_path(output, "output")

    files = iter_files(assets_root)
    thumbnail_map = build_thumbnail_map(files)
    records = []
    by_source = Counter()
    by_group = Counter()
    by_kind = Counter()
    by_extension = Counter()
    with_physical_profile = 0

    for index, path in enumerate(sorted(files, key=lambda item: relative_path(item).lower())):
        try:
            stat = path.stat()
        except OSError:
            continue

        source, group, category, kind, role = classify(path)
        extension = path.suffix.lower().lstrip(".") or "无扩展名"
        size = stat.st_size
        record = {
            "id": index,
            "key": relative_path(path),
            "name": path.name,
            "path": relative_path(path),
            "source": source,
            "group": group,
            "category": category,
            "kind": kind,
            "role": role,
            "extension": extension,
            "size": size,
            "modified": datetime.fromtimestamp(
                stat.st_mtime, tz=timezone.utc
            ).isoformat(),
        }
        if callable(build_file_physical_profile):
            physical_profile = build_file_physical_profile(path, kind)
            if physical_profile:
                record["physical_profile"] = physical_profile
                source_evidence = physical_profile.get("source_evidence") if isinstance(physical_profile, dict) else None
                math_model = physical_profile.get("math_model") if isinstance(physical_profile, dict) else None
                if source_evidence:
                    record["source_evidence"] = source_evidence
                if math_model:
                    record["math_model"] = math_model
                with_physical_profile += 1
        if role == "primary":
            thumbnail = find_thumbnail(path, thumbnail_map)
            if thumbnail:
                record["thumbnail"] = thumbnail
        records.append(record)
        by_source[source] += 1
        by_group[group] += 1
        by_kind[kind] += 1
        by_extension[extension] += 1

    payload = {
        "schema_version": 2,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": project_relative(assets_root),
        "copy_root": copy_root,
        "asset_base_url": asset_base_url,
        "summary": {
            "files": len(records),
            "primary_assets": sum(item["role"] == "primary" for item in records),
            "with_thumbnails": sum("thumbnail" in item for item in records),
            "with_physical_profile": with_physical_profile,
            "bytes": sum(item["size"] for item in records),
            "sources": dict(sorted(by_source.items())),
            "groups": dict(sorted(by_group.items())),
            "kinds": dict(sorted(by_kind.items())),
            "extensions": dict(by_extension.most_common()),
        },
        "items": records,
    }
    output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return payload


def parse_args() -> tuple[Path, Path, str, str]:
    parser = ArgumentParser(description="Build a searchable SimReady asset index.")
    parser.add_argument("--assets-root", type=Path, default=ASSETS_ROOT)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--copy-root", default=COPY_ROOT)
    parser.add_argument("--asset-base-url", default=ASSET_BASE_URL)
    args = parser.parse_args()
    return args.assets_root, args.output, args.copy_root.rstrip("/"), args.asset_base_url.strip()


if __name__ == "__main__":
    try:
        result = build_index(*parse_args())
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(2)

    summary = result["summary"]
    if summary["files"] == 0:
        print(f"Warning: no files found under {result['root']}", file=sys.stderr)
    print(
        "Indexed {files} files, {primary_assets} primary assets, "
        "{with_thumbnails} thumbnails, {with_physical_profile} physical profiles, {bytes} bytes".format(**summary)
    )
    print("Kinds:", ", ".join(f"{key}={value}" for key, value in summary["kinds"].items()))
