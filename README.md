# Ten Thousand Blender Objects

A public-domain CC0-1.0 museum of everyday 3D objects sculpted in Blender and submitted as self-contained embedded glTF 2.0 bundles (`parts/<id>/part.gltf` and `part.json`, at most 2 MiB total).

## Opening Collection

- **100 initial museum plinths** (`desk/items/o0001.json` through `o0100.json`), expandable to `o10000`.
- **Six founding sculpted CC0 objects** (`parts/o0001` through `o0006`): Espresso Moka Pot, Brass Banker Desk Lamp, Twin-Lens Reflex Camera, Bentwood Bistro Chair, Terracotta Bonsai Planter, and Brass Mechanical Metronome.

## Local Verification

```sh
node tools/desk-check/local.mjs parts/o0001
npm test
```
