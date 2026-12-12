import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { PerspectiveCamera, Vector3 } from '../vendor/three.mjs';
import { frameExhibit } from '../src/gallery-frame.js';

const items = JSON.parse(readFileSync(new URL('../parts/index.json', import.meta.url), 'utf8')).items;
const offset = {
  id: 'future', street_placement: { position: [4, 0.1, 8], rotation_y_deg: 73 },
  footprint_m: [3, 1], geometry: { bounds: { min: [-1.3, 0, -0.4], max: [1.5, 1.2, 0.5], extent: [2.8, 1.2, 0.9] } },
};

test('both sides of each exhibit and open ticket fit the phone and desktop camera', () => {
  for (const item of [...items, offset]) {
    const [w, d] = item.footprint_m;
    const { min, max } = item.geometry?.bounds ?? { min: [-w / 2, 0, -d / 2], max: [w / 2, item.max_height_m, d / 2] };
    const origin = new Vector3(...item.street_placement.position);
    const yaw = (item.street_placement.rotation_y_deg ?? 0) * Math.PI / 180;
    for (const aspect of [270 / 420, 340 / 420, 890 / 540]) {
      const { pos, target } = frameExhibit(item, aspect);
      const camera = new PerspectiveCamera(42, aspect, 0.1, 400);
      camera.position.set(...pos);
      camera.lookAt(new Vector3(...target));
      camera.updateMatrixWorld();
      let coverage = 0;
      for (const x of [min[0], max[0]]) for (const y of [min[1], max[1]]) for (const z of [min[2], max[2]]) {
        const p = new Vector3(x, y, z).applyAxisAngle(new Vector3(0, 1, 0), yaw).add(origin).project(camera);
        assert.ok(Math.abs(p.z) < 1, item.id);
        coverage = Math.max(coverage, Math.abs(p.x), Math.abs(p.y));
      }
      assert.ok(coverage <= 0.881 && coverage > 0.8, item.id);
    }
  }
});
