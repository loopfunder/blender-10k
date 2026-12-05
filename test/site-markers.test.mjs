import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from '../vendor/three.mjs';
import { createSiteMarkers } from '../src/site-markers.js';

const mats = () => ({
  builtMat: new THREE.MeshStandardMaterial(),
  openMat: new THREE.MeshStandardMaterial(),
  revealMat: new THREE.MeshStandardMaterial(),
  trimMat: new THREE.MeshStandardMaterial(),
});

function geometriesIn(root) {
  const set = new Set();
  root.traverse((o) => { if (o.geometry) set.add(o.geometry); });
  return set;
}

test('a 100-slot hall shares a fixed set of geometries instead of one per plinth', () => {
  const kit = createSiteMarkers({ floorY: -0.34, plinthHeight: 0.34, ...mats() });
  const hall = new THREE.Group();
  for (let i = 0; i < 100; i++) {
    const x = (i % 10) * 3;
    const z = Math.floor(i / 10) * 3;
    const built = i < 5;
    hall.add(kit.plinth(x, z, 0.8 + (i % 4) * 0.2, 0.6 + (i % 3) * 0.3, built));
    if (!built) {
      const { line, hit } = kit.openSlot(`o${i}`, x, z, 0.8, 1.2 + (i % 5) * 0.4, 0.6, { color: 0x2c6e5a });
      hall.add(line, hit);
    }
  }
  const geos = geometriesIn(hall);
  assert.equal(geos.size, 2, 'one unit box and one unit outline for the whole hall');
  assert.deepEqual([...geos].sort((a, b) => a.id - b.id), kit.geometries().sort((a, b) => a.id - b.id));
});

test('scaled shared boxes keep each plinth and open slot at its own size and stay clickable', () => {
  const kit = createSiteMarkers({ floorY: -0.34, plinthHeight: 0.34, ...mats() });
  const plinth = kit.plinth(4, -2, 1.2, 0.9, true);
  plinth.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(plinth);
  assert.ok(Math.abs(box.max.y - 0) < 0.02, 'top of the plinth (with its trim collar) is at y = 0');
  assert.ok(Math.abs(box.min.y + 0.34) < 1e-6, 'it stands on the floor');
  assert.ok(Math.abs(box.max.x - box.min.x - (1.2 + 0.28 + 0.015)) < 1e-6);

  const { line, hit } = kit.openSlot('o0042', 10, 5, 1.5, 2.4, 0.8, { color: 0x9b5c22, opacity: 0.45 });
  line.updateMatrixWorld(true);
  hit.updateMatrixWorld(true);
  const outline = new THREE.Box3().setFromObject(line);
  assert.ok(Math.abs(outline.max.y - 2.4) < 1e-6 && Math.abs(outline.min.y) < 1e-6);
  assert.ok(Math.abs(outline.max.x - outline.min.x - 1.5) < 1e-6);

  const ray = new THREE.Raycaster(new THREE.Vector3(10, 1.2, 20), new THREE.Vector3(0, 0, -1));
  const hits = ray.intersectObject(hit);
  assert.equal(hits.length > 0, true);
  assert.equal(hits[0].object.userData.id, 'o0042');
  assert.ok(Math.abs(hits[0].point.z - 5.4) < 1e-6, 'the hit box is as deep as the slot');
  assert.notEqual(line.material, kit.openSlot('o1', 0, 0, 1, 1, 1, { color: 0 }).line.material, 'each outline keeps its own highlight');
});

test('disposing the kit frees its shared geometries', () => {
  const kit = createSiteMarkers({ floorY: 0, plinthHeight: 0.3, ...mats() });
  let disposed = 0;
  for (const g of kit.geometries()) g.addEventListener('dispose', () => { disposed += 1; });
  kit.dispose();
  assert.equal(disposed, 2);
});
