import test from 'node:test';
import assert from 'node:assert/strict';
import { declutterPlates } from '../src/plate-layout.js';

test('overlapping labels: the nearest one shows, the selected one always shows', () => {
  const plates = [
    { id: 'far', x: 100, y: 100, w: 120, h: 30, depth: 0.9 },
    { id: 'near', x: 110, y: 104, w: 120, h: 30, depth: 0.2 },
    { id: 'apart', x: 400, y: 100, w: 120, h: 30, depth: 0.95 },
  ];
  assert.deepEqual([...declutterPlates(plates)].sort(), ['apart', 'near']);
  plates[0].pinned = true;
  assert.deepEqual([...declutterPlates(plates)].sort(), ['apart', 'far']);
  assert.equal(declutterPlates([]).size, 0);
  const stack = Array.from({ length: 30 }, (_, i) => ({ id: `p${i}`, x: 200 + i, y: 200, w: 140, h: 34, depth: i }));
  assert.deepEqual([...declutterPlates(stack)], ['p0']);
});

test('the opening view frames the built objects, wherever they are in the hall', async () => {
  const { frameBuilt } = await import('../src/gallery-frame.js');
  assert.equal(frameBuilt([]), null);
  const built = [
    { x: 5.1, z: -15.3, height: 0.55 }, { x: 8.5, z: -15.3, height: 0.68 }, { x: 11.9, z: -15.3, height: 0.66 },
    { x: 5.1, z: -11.9, height: 0.94 }, { x: -11.9, z: -5.1, height: 1.6 },
  ];
  const tanV = Math.tan((42 * Math.PI) / 360);
  for (const aspect of [0.8, 1.65]) {
    const { pos, target } = frameBuilt(built, aspect);
    assert.ok(target[0] > 5 && target[2] < -11, 'aims at the cluster of four, not the lone object');
    assert.ok(pos[1] > 0.5 && Math.abs(pos[0]) < 22 && Math.abs(pos[2]) < 22, 'camera stays inside the hall');
    const f = target.map((v, i) => v - pos[i]);
    const fl = Math.hypot(...f);
    for (const b of built.slice(0, 4)) {
      const d = [b.x - pos[0], b.height / 2 - pos[1], b.z - pos[2]];
      const along = (d[0] * f[0] + d[1] * f[1] + d[2] * f[2]) / fl;
      const off = Math.sqrt(Math.max(0, d[0] ** 2 + d[1] ** 2 + d[2] ** 2 - along ** 2));
      assert.ok(along > 0 && off / along <= tanV * Math.max(1, aspect), `object at ${b.x},${b.z} is in view`);
    }
  }
  const lone = frameBuilt([{ x: 0, z: 0, height: 1 }]);
  assert.ok(Math.hypot(lone.pos[0], lone.pos[2]) >= 3, 'never framed from inside the object');
});
