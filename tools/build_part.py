#!/usr/bin/env python3
"""
Blender builder & embedded glTF 2.0 exporter for blender-10k.

Executes `parts/<id>/build.py` (`mod.build()`) inside a clean factory-empty
Blender 5.3.0 scene and writes a self-contained embedded `part.gltf` (with
base64 data URIs for buffers and JPEG/PNG textures).

Usage:
  blender --background --factory-startup --disable-autoexec --offline-mode \
    --python-exit-code 1 --python tools/build_part.py -- parts/o0001 [--out /path/to/out.gltf]
"""

import base64
import builtins
import importlib.util
import json
import shutil
import sys
import tempfile
from pathlib import Path

import bpy

sys.dont_write_bytecode = True

ALLOWED_IMPORT_MODULES = frozenset({"bpy", "bmesh", "mathutils", "math"})
_REAL_IMPORT = builtins.__import__

SAFE_BUILTIN_NAMES = (
    "abs",
    "all",
    "any",
    "bool",
    "chr",
    "dict",
    "divmod",
    "enumerate",
    "filter",
    "float",
    "frozenset",
    "hash",
    "int",
    "isinstance",
    "issubclass",
    "iter",
    "len",
    "list",
    "map",
    "max",
    "min",
    "next",
    "ord",
    "pow",
    "print",
    "range",
    "repr",
    "reversed",
    "round",
    "set",
    "slice",
    "sorted",
    "str",
    "sum",
    "tuple",
    "zip",
    "ArithmeticError",
    "AssertionError",
    "AttributeError",
    "Exception",
    "IndexError",
    "KeyError",
    "LookupError",
    "NotImplementedError",
    "OverflowError",
    "RuntimeError",
    "StopIteration",
    "TypeError",
    "ValueError",
    "ZeroDivisionError",
)


def _restricted_import(name, globals=None, locals=None, fromlist=(), level=0):
    if level != 0:
        raise ImportError("Relative imports are disallowed in build.py")
    if not isinstance(name, str) or not name:
        raise ImportError("Invalid module name")
    root = name.split(".", 1)[0]
    if root not in ALLOWED_IMPORT_MODULES:
        raise ImportError(f"Disallowed import in build.py: {name!r}")
    if root == "bpy" and (name != "bpy" or fromlist):
        raise ImportError("Disallowed bpy sub-import; use 'import bpy'")
    return _REAL_IMPORT(name, globals, locals, fromlist, level)


def _make_safe_builtins() -> dict:
    safe = {name: getattr(builtins, name) for name in SAFE_BUILTIN_NAMES}
    safe["__import__"] = _restricted_import
    return safe


def parse_cli_args():
    argv = sys.argv
    if "--" not in argv:
        raise SystemExit("Usage: blender -b --factory-startup -P tools/build_part.py -- <part_dir> [--out <path>]")
    args = argv[argv.index("--") + 1:]
    if not args:
        raise SystemExit("Missing <part_dir> argument")
    part_dir = Path(args[0]).resolve()
    out_path = part_dir / "part.gltf"
    if "--out" in args:
        idx = args.index("--out")
        out_path = Path(args[idx + 1]).resolve()
    return part_dir, out_path


def _resolve_contained(base_dir: Path, rel_uri: str, kind: str) -> Path:
    if not rel_uri or rel_uri.startswith("/") or "\\" in rel_uri:
        raise ValueError(f"Disallowed {kind} URI: {rel_uri!r}")
    resolved = (base_dir / rel_uri).resolve()
    if not resolved.is_relative_to(base_dir):
        raise ValueError(f"{kind.capitalize()} URI escapes export directory: {rel_uri!r}")
    return resolved


def _validate_image_names():
    for img in list(getattr(bpy.data, "images", ())):
        name = getattr(img, "name", "")
        if (
            not isinstance(name, str)
            or not name
            or "/" in name
            or "\\" in name
            or ".." in name
            or "\x00" in name
            or name.startswith(".")
        ):
            raise ValueError(f"Disallowed image name before export: {name!r}")
        source = getattr(img, "source", "GENERATED")
        if source != "GENERATED":
            raise ValueError(f"Disallowed external image source {source!r} on {name!r}")
        filepath = getattr(img, "filepath", "") or ""
        filepath_raw = getattr(img, "filepath_raw", "") or ""
        if filepath or filepath_raw:
            raise ValueError(f"Disallowed image filepath on {name!r}")


def _strip_disallowed_scene_items():
    for obj in list(bpy.data.objects):
        if obj.type not in {"MESH", "CURVE", "SURFACE", "META", "EMPTY"}:
            bpy.data.objects.remove(obj, do_unlink=True)
    for action in list(bpy.data.actions):
        bpy.data.actions.remove(action)
    for cam in list(bpy.data.cameras):
        bpy.data.cameras.remove(cam)
    for light in list(bpy.data.lights):
        bpy.data.lights.remove(light)
    _validate_image_names()


def inline_gltf(sep_gltf_path: Path, out_gltf_path: Path):
    """Inline GLTF_SEPARATE .bin and image files into a self-contained embedded glTF 2.0 JSON."""
    base_dir = sep_gltf_path.parent.resolve()
    doc = json.loads(sep_gltf_path.read_text(encoding="utf-8"))

    for forbidden in ("cameras", "lights", "skins", "animations"):
        doc.pop(forbidden, None)

    for buf in doc.get("buffers", []):
        uri = buf.get("uri", "")
        if uri and not uri.startswith("data:"):
            buf_file = _resolve_contained(base_dir, uri, "buffer")
            raw = buf_file.read_bytes()
            buf["uri"] = "data:application/octet-stream;base64," + base64.b64encode(raw).decode("ascii")

    for img in doc.get("images", []):
        uri = img.get("uri", "")
        if not uri:
            if "bufferView" in img:
                continue
            raise RuntimeError("Exported image is missing both uri and bufferView")
        if not uri.startswith("data:"):
            img_file = _resolve_contained(base_dir, uri, "image")
            raw = img_file.read_bytes()
            ext = img_file.suffix.lower()
            mime = img.get("mimeType") or ("image/png" if ext == ".png" else "image/jpeg")
            img["mimeType"] = mime
            img["uri"] = f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")

    out_gltf_path.parent.mkdir(parents=True, exist_ok=True)
    out_gltf_path.write_text(json.dumps(doc, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")


def main():
    part_dir, out_path = parse_cli_args()
    build_py = part_dir / "build.py"
    if not build_py.is_file():
        raise FileNotFoundError(f"Missing build.py at {build_py}")

    bpy.ops.wm.read_factory_settings(use_empty=True)

    spec = importlib.util.spec_from_file_location("prop_build", str(build_py))
    mod = importlib.util.module_from_spec(spec)
    safe_builtins = _make_safe_builtins()
    mod.__dict__["__builtins__"] = safe_builtins
    spec.loader.exec_module(mod)
    if not hasattr(mod, "build") or not callable(mod.build):
        raise RuntimeError(f"{build_py} must define a callable build() function")
    mod.__dict__["__builtins__"] = safe_builtins
    mod.build()

    _strip_disallowed_scene_items()
    _validate_image_names()

    tmp_dir = Path(tempfile.mkdtemp(prefix="b10k_export_"))
    try:
        sep_gltf = tmp_dir / "part.gltf"
        bpy.ops.export_scene.gltf(
            filepath=str(sep_gltf),
            export_format="GLTF_SEPARATE",
            export_image_format="JPEG",
            export_jpeg_quality=82,
            export_yup=True,
            export_apply=True,
            export_texcoords=True,
            export_normals=True,
            export_materials="EXPORT",
            export_cameras=False,
            export_lights=False,
            export_animations=False,
            export_skins=False,
            export_morph=False,
        )
        inline_gltf(sep_gltf, out_path)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    size_kb = out_path.stat().st_size / 1024.0
    print(f"Built {part_dir.name} -> {out_path} ({size_kb:.1f} KiB)")


if __name__ == "__main__":
    main()
