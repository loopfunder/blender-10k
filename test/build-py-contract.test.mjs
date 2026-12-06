import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadProject } from '../tools/desk-check/lib/common.mjs';
import { verifyPartBundle } from '../tools/desk-check/prop-part.mjs';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const AST_CHECK = join(ROOT, 'tools/desk-check/ast-check.py');

function loadSeedBundle(id) {
  const gltfText = readFileSync(join(ROOT, 'test/fixtures', id, 'part.gltf'), 'utf8');
  const metaText = readFileSync(join(ROOT, 'test/fixtures', id, 'part.json'), 'utf8');
  const spec = JSON.parse(readFileSync(join(ROOT, 'desk/items', `${id}.json`), 'utf8')).spec;
  return {
    spec,
    files: [
      { rel: 'part.gltf', bytes: Buffer.byteLength(gltfText, 'utf8'), text: gltfText },
      { rel: 'part.json', bytes: Buffer.byteLength(metaText, 'utf8'), text: metaText },
    ],
  };
}

function runAstCheck(source) {
  const dir = mkdtempSync(join(tmpdir(), 'b10k-ast-'));
  try {
    const file = join(dir, 'build.py');
    writeFileSync(file, source, 'utf8');
    const res = spawnSync('python3', [AST_CHECK, file], { encoding: 'utf8' });
    return { status: res.status, json: JSON.parse(res.stdout) };
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

describe('3-file bundle contract and build.py AST policy', () => {
  it('configures desk/project.json for 3-file bundles and Blender 5.3.0 rebuild_worker', () => {
    const project = loadProject(join(ROOT, 'desk/project.json'));
    assert.equal(project.slots[0].max_files, 3);
    assert.equal(project.slots[0].max_bytes, 2097152);
    assert.equal(project.slots[0].max_build_py_bytes, 65536);
    assert.equal(project.rebuild_worker.blender_version, '5.3.0');
    assert.equal(project.rebuild_worker.tolerances.vertex_count_diff, 0);
    assert.equal(project.rebuild_worker.tolerances.triangle_count_diff, 0);
  });

  it('accepts valid 3-file bundles with build.py and rejects invalid build.py payloads', () => {
    const { spec, files } = loadSeedBundle('o0001');
    assert.equal(spec.limits.max_files, 3);
    assert.equal(spec.limits.max_build_py_bytes, 65536);

    const validPy = 'import bpy\n\ndef build():\n    pass\n';
    const okRes = verifyPartBundle({
      itemId: 'o0001',
      files: [...files, { rel: 'build.py', bytes: Buffer.byteLength(validPy, 'utf8'), text: validPy }],
      spec,
    });
    assert.equal(okRes.accepted, true, okRes.reason);
    assert.equal(okRes.stats.file_count, 3);

    const emptyRes = verifyPartBundle({
      itemId: 'o0001',
      files: [...files, { rel: 'build.py', bytes: 0, text: '' }],
      spec,
    });
    assert.equal(emptyRes.accepted, false);
    assert.match(emptyRes.reason, /empty/);

    const noDefRes = verifyPartBundle({
      itemId: 'o0001',
      files: [...files, { rel: 'build.py', bytes: 20, text: 'import bpy\nx = 1\n' }],
      spec,
    });
    assert.equal(noDefRes.accepted, false);
    assert.match(noDefRes.reason, /def build/);

    const bigPy = 'import bpy\ndef build():\n    pass\n' + '#'.repeat(66000);
    const bigRes = verifyPartBundle({
      itemId: 'o0001',
      files: [...files, { rel: 'build.py', bytes: Buffer.byteLength(bigPy, 'utf8'), text: bigPy }],
      spec,
    });
    assert.equal(bigRes.accepted, false);
    assert.match(bigRes.reason, /exceeds maximum allowed/);
  });

  it('ast-check.py allows clean bpy/bmesh/mathutils/math build() scripts and blocks unsafe constructs', () => {
    const clean = runAstCheck([
      'import bpy',
      'import bmesh',
      'import math',
      'from mathutils import Vector, noise',
      '',
      'def build():',
      '    v = Vector((math.cos(0.0), 0.0, 0.0))',
      '    return v',
      '',
    ].join('\n'));
    assert.equal(clean.status, 0);
    assert.equal(clean.json.ok, true);

    const badCases = [
      ['forbidden import os', 'import os\nimport bpy\ndef build():\n    pass\n'],
      ['forbidden open()', 'import bpy\ndef build():\n    open("/etc/passwd")\n'],
      ['forbidden eval()', 'import bpy\ndef build():\n    eval("1+1")\n'],
      ['forbidden getattr()', 'import bpy\ndef build():\n    getattr(bpy, "ops")\n'],
      ['forbidden bpy alias', 'import bpy as b\ndef build():\n    pass\n'],
      ['forbidden from bpy', 'from bpy import data\ndef build():\n    pass\n'],
      ['forbidden wm operator', 'import bpy\ndef build():\n    bpy.ops.wm.read_factory_settings()\n'],
      ['forbidden images.load', 'import bpy\ndef build():\n    bpy.data.images.load("x.png")\n'],
      ['missing def build()', 'import bpy\ndef make():\n    pass\n'],
      ['forbidden dunder', 'import bpy\ndef build():\n    return bpy.__class__\n'],
    ];

    for (const [label, src] of badCases) {
      const res = runAstCheck(src);
      assert.equal(res.status, 1, `expected failure for ${label}`);
      assert.equal(res.json.ok, false, `expected ok=false for ${label}`);
    }
  });
});
