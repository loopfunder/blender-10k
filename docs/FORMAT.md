# Bundle Format: Ten Thousand Blender Objects

Each contribution lives under `parts/<id>/` (`o0001` through `o10000`) and must contain **all 3 required UTF-8 files** (`build.py`, `part.gltf`, and `part.json`, at most **8 MiB** combined):

1. `build.py` (required): deterministic Blender 5.3.0 Python script (at most 64 KiB) defining a top-level `def build():` entry point using only `bpy`, `bmesh`, `mathutils`, and `math`. Must pass `tools/desk-check/ast-check.py` and reproduce `part.gltf` via `tools/build_part.py` and `tools/desk-check/rebuild-compare.py`.
2. `part.gltf` (required): self-contained glTF 2.0 JSON with embedded base64 data URIs (zero external URIs or texture links), grounded flat at `Y = 0` inside the slot's declared footprint and height envelope.
3. `part.json` (required): JSON metadata object with exact keys `title`, `note`, `licence` (`"CC0-1.0"`), `tool`, and `tool_version`.
