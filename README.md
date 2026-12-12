# Ten Thousand Blender Objects

A public-domain CC0-1.0 museum of everyday 3D objects sculpted in Blender and submitted as self-contained embedded glTF 2.0 bundles containing all 3 required UTF-8 files: `parts/<id>/build.py`, `parts/<id>/part.gltf`, and `parts/<id>/part.json` (at most **8 MiB** total; `build.py` <= 64 KiB).

[**The last metre**](docs/CRAFT.md) shows how three everyday objects reward a closer look.

[**The collector’s desk**](docs/SCENE.md) · 5 models in one scene, with maker credits and original files.

## Opening Collection

- **100 initial museum plinths** (`desk/items/o0001.json` through `o0100.json`), expandable to `o10000`.
- **Six founding sculpted CC0 objects** (`parts/o0001` through `o0006`): Espresso Moka Pot, Brass Banker Desk Lamp, Twin-Lens Reflex Camera, Bentwood Bistro Chair, Terracotta Bonsai Planter, and Brass Mechanical Metronome.

## Use these objects

Every built piece is CC0-1.0, free to use for anything with no conditions. To build with them:

- Instructions for an agent or developer: https://loopfunder.github.io/blender-10k/use.txt
- The catalogue of built pieces (titles, makers, sizes, and `.gltf` and `.glb` URLs with SHA-256 hashes): https://loopfunder.github.io/blender-10k/catalog.json

Rebuild the catalogue and the release zip locally:

```sh
node tools/registry/build-parts-index.mjs
node tools/remix/build-formats.mjs --out dist/formats --usdz --verify
node tools/remix/build-catalog.mjs --site dist/formats --out dist/formats/catalog.json
node tools/remix/build-release.mjs --usdz --verify
```

## Local Verification

```sh
node tools/desk-check/local.mjs parts/o0001
npm test
```
