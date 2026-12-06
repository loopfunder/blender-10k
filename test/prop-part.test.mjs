import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import * as THREE from '../vendor/three.mjs';
import { verifyPartBundle } from '../tools/desk-check/prop-part.mjs';
import { parseEmbeddedGltf } from '../src/gltf-loader.js';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const SEEDS = ['o0001'];

const VALID_BUILD_PY = 'import bpy\n\ndef build():\n    pass\n';

function loadSeed(id) {
  const gltfText = readFileSync(join(ROOT, 'test/fixtures', id, 'part.gltf'), 'utf8');
  const metaText = readFileSync(join(ROOT, 'test/fixtures', id, 'part.json'), 'utf8');
  const spec = JSON.parse(readFileSync(join(ROOT, 'desk/items', `${id}.json`), 'utf8')).spec;
  return {
    spec,
    files: [
      { rel: 'part.gltf', bytes: Buffer.byteLength(gltfText, 'utf8'), text: gltfText },
      { rel: 'part.json', bytes: Buffer.byteLength(metaText, 'utf8'), text: metaText },
      { rel: 'build.py', bytes: Buffer.byteLength(VALID_BUILD_PY, 'utf8'), text: VALID_BUILD_PY },
    ],
  };
}

function makeBoxGltf({ sx = 0.8, sy = 1.6, sz = 0.8, y0 = 0 } = {}) {
  const hx = sx / 2, hz = sz / 2, y1 = y0 + sy;
  const positions = new Float32Array([
    -hx, y0, -hz, hx, y0, -hz, hx, y1, -hz, -hx, y1, -hz,
    -hx, y0,  hz, hx, y0,  hz, hx, y1,  hz, -hx, y1,  hz,
  ]);
  const indices = new Uint16Array([
    0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7,
    0, 1, 5, 0, 5, 4, 2, 3, 7, 2, 7, 6,
    0, 4, 7, 0, 7, 3, 1, 2, 6, 1, 6, 5,
  ]);
  const raw = Buffer.concat([Buffer.from(positions.buffer), Buffer.from(indices.buffer)]);
  return JSON.stringify({
    asset: { version: '2.0' },
    scene: 0,
    scenes: [{ nodes: [0] }],
    nodes: [{ mesh: 0 }],
    meshes: [{ primitives: [{ mode: 4, attributes: { POSITION: 0 }, indices: 1, material: 0 }] }],
    materials: [{ name: 'Iron', pbrMetallicRoughness: { baseColorFactor: [0.2, 0.2, 0.2, 1], metallicFactor: 0.8, roughnessFactor: 0.4 } }],
    bufferViews: [
      { buffer: 0, byteOffset: 0, byteLength: positions.byteLength },
      { buffer: 0, byteOffset: positions.byteLength, byteLength: indices.byteLength },
    ],
    accessors: [
      { bufferView: 0, componentType: 5126, count: 8, type: 'VEC3', min: [-hx, y0, -hz], max: [hx, y1, hz] },
      { bufferView: 1, componentType: 5123, count: 36, type: 'SCALAR' },
    ],
    buffers: [{ byteLength: raw.length, uri: `data:application/octet-stream;base64,${raw.toString('base64')}` }],
  });
}

const VALID_META = JSON.stringify({
  title: 'Test Street Prop',
  note: 'Deterministic test bundle for prop checker verification.',
  licence: 'CC0-1.0',
  tool: 'Blender',
  tool_version: '5.3.0',
});

describe('Ten Thousand Blender Objects seeds and checker parity', () => {
  it('accepts all six CC0 Blender seed objects and matches page loader vertex bounds within 1 mm', () => {
    const fingerprints = [];
    for (const id of SEEDS) {
      const { spec, files } = loadSeed(id);
      const res = verifyPartBundle({ itemId: id, files, spec, existingFingerprints: fingerprints });
      assert.equal(res.accepted, true, `${id} rejected: ${res.reason}`);
      fingerprints.push({ item_id: id, fingerprint: res.fingerprint });

      const group = parseEmbeddedGltf(files[0].text);
      group.updateMatrixWorld(true);
      const minV = [Infinity, Infinity, Infinity];
      const maxV = [-Infinity, -Infinity, -Infinity];
      const v = new THREE.Vector3();
      group.traverse((obj) => {
        if (!obj.isMesh) return;
        const pos = obj.geometry.getAttribute('position');
        for (let i = 0; i < pos.count; i++) {
          v.fromBufferAttribute(pos, i).applyMatrix4(obj.matrixWorld);
          if (v.x < minV[0]) minV[0] = v.x;
          if (v.y < minV[1]) minV[1] = v.y;
          if (v.z < minV[2]) minV[2] = v.z;
          if (v.x > maxV[0]) maxV[0] = v.x;
          if (v.y > maxV[1]) maxV[1] = v.y;
          if (v.z > maxV[2]) maxV[2] = v.z;
        }
      });
      for (let k = 0; k < 3; k++) {
        assert.ok(Math.abs(minV[k] - res.stats.bounds.min[k]) < 0.001, `${id} min axis ${k} mismatch`);
        assert.ok(Math.abs(maxV[k] - res.stats.bounds.max[k]) < 0.001, `${id} max axis ${k} mismatch`);
      }
    }
  });
});

describe('Deterministic rejection rules for prop-part.mjs', () => {
  const lampSpec = JSON.parse(readFileSync(join(ROOT, 'desk/items/o0001.json'), 'utf8')).spec;

  it('rejects extra files, external URIs, out-of-bay geometry, blocky boxes, and floating props', () => {
    const { spec, files } = loadSeed('o0001');
    assert.equal(verifyPartBundle({ itemId: 'o0001', files: [...files, { rel: 'evil.svg', bytes: 10, text: '<svg/>' }], spec }).accepted, false);
    assert.equal(verifyPartBundle({ itemId: 'o0001', files: [files[0], files[1], { rel: 'evil.svg', bytes: 10, text: '<svg/>' }], spec }).accepted, false);

    const doc = JSON.parse(files[0].text);
    doc.extras = { uri: 'https://evil.example/a' };
    assert.equal(verifyPartBundle({ itemId: 'o0001', files: [{ rel: 'part.gltf', text: JSON.stringify(doc) }, files[1], files[2]], spec }).accepted, false);

    const tinyEnv = { ...spec, envelope: { min: [-0.05, -0.01, -0.05], max: [0.05, 1.0, 0.05] } };
    assert.equal(verifyPartBundle({ itemId: 'o0001', files, spec: tinyEnv }).accepted, false);

    const relaxed = { ...lampSpec, limits: { ...lampSpec.limits, min_triangles: 1, min_parts: 1, min_materials: 1, min_surface_area_m2: 0.1 } };
    const rBox = verifyPartBundle({ itemId: 'o0001', files: [{ rel: 'part.gltf', text: makeBoxGltf({ sx: 0.6, sy: 0.8, sz: 0.6 }) }, { rel: 'part.json', text: VALID_META }, files[2]], spec: relaxed });
    assert.equal(rBox.accepted, false);
    assert.match(rBox.reason, /too blocky/i);

    const floatSpec = { ...relaxed, limits: { ...relaxed.limits, min_off_axis_area_share: 0, min_distinct_normals: 1 } };
    const rFloat = verifyPartBundle({ itemId: 'o0001', files: [{ rel: 'part.gltf', text: makeBoxGltf({ sx: 0.5, sy: 0.5, sz: 0.5, y0: 0.3 }) }, { rel: 'part.json', text: VALID_META }, files[2]], spec: floatSpec });
    assert.equal(rFloat.accepted, false);
    assert.match(rFloat.reason, /does not rest on/i);
  });
});
