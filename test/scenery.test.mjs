import test from 'node:test';
import assert from 'node:assert/strict';
import * as T from '../vendor/three.mjs';

test('the colonnade surrounds the 34 m plinth grid and rises above eye level', async () => {
  const stage = await import('../src/scenery.js').catch((e) => {
    if (e.code !== 'ERR_MODULE_NOT_FOUND') throw e;
  });
  assert.ok(stage?.buildScenery, 'missing environmental geometry');
  const group = stage.buildScenery(5);
  const box = new T.Box3().setFromObject(group);
  assert.ok(box.min.x < -17 && box.max.x > 17 && box.max.y > 6);
  let draws = 0;
  group.traverse((mesh) => {
    if (!mesh.isMesh) return;
    draws++;
    if (!mesh.isInstancedMesh) return;
    for (let i = 0; i < mesh.count; i++) {
      const m = new T.Matrix4();
      mesh.getMatrixAt(i, m);
      assert.ok(m.determinant() > 0, 'finite, non-degenerate instance');
    }
  });
  assert.ok(draws > 0 && draws <= 18, 'bounded scenery draw calls');
});

test('the gallery floor has a repeating parquet inlay pattern', async () => {
  const { parquet } = await import('../src/scenery.js');
  assert.ok(parquet);
  const tile = parquet({
    getContext() {
      return {
        createImageData: (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }),
        putImageData: (image) => {
          this.data = image.data;
        },
      };
    },
  });
  assert.equal(tile.wrapS, T.RepeatWrapping);
  assert.equal(tile.wrapT, T.RepeatWrapping);
  assert.ok(tile.image.width >= 256);
  assert.ok(new Set(tile.image.data).size > 50);
});

test('the brass frieze is batched and has finite bounds', async () => {
  const { buildScenery } = await import('../src/scenery.js');
  const scene = buildScenery(5);
  const batch = scene.children.find((child) => child.material?.name === 'brass frieze');
  assert.ok(batch?.isInstancedMesh && batch.count > 6);
  const box = new T.Box3().setFromObject(batch);
  assert.ok(!box.isEmpty() && Number.isFinite(box.min.x + box.max.y + box.min.z));
});
