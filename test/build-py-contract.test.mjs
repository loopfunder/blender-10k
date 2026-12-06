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
const REBUILD_COMPARE = join(ROOT, 'tools/desk-check/rebuild-compare.py');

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

  it('accepts valid 3-file bundles with build.py and rejects missing or invalid build.py payloads', () => {
    const { spec, files } = loadSeedBundle('o0001');
    assert.equal(spec.limits.max_files, 3);
    assert.equal(spec.limits.max_build_py_bytes, 65536);

    const missingPyRes = verifyPartBundle({
      itemId: 'o0001',
      files,
      spec,
    });
    assert.equal(missingPyRes.accepted, false);
    assert.match(missingPyRes.reason, /missing required bundle file build\.py/);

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
      '    mesh = bpy.data.meshes.new("m")',
      '    obj = bpy.data.objects.new("o", mesh)',
      '    mat = bpy.data.materials.new(name="mat")',
      '    img = bpy.data.images.new("alb", width=4, height=4, alpha=False)',
      '    bpy.context.scene.collection.objects.link(obj)',
      '    bpy.context.view_layer.update()',
      '    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]',
      '    _ = bpy.data.objects["o"]',
      '    return v, mat, img, objs',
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
      ['forbidden from bpy.ops', 'from bpy.ops import text\ndef build():\n    pass\n'],
      ['forbidden wm operator', 'import bpy\ndef build():\n    bpy.ops.wm.read_factory_settings()\n'],
      ['forbidden ops alias', 'import bpy\ndef build():\n    ops = bpy.ops\n    ops.wm.read_factory_settings()\n'],
      ['forbidden bpy.ops.mesh', 'import bpy\ndef build():\n    bpy.ops.mesh.primitive_cube_add()\n'],
      ['forbidden data alias', 'import bpy\ndef build():\n    d = bpy.data\n    d.images.load("/etc/passwd")\n'],
      ['forbidden bpy.context alias', 'import bpy\ndef build():\n    c = bpy.context\n    return c\n'],
      ['forbidden bpy.data.images alias', 'import bpy\ndef build():\n    imgs = bpy.data.images\n    return imgs\n'],
      ['forbidden bare bpy alias', 'import bpy\ndef build():\n    b = bpy\n    return b\n'],
      ['forbidden images.load', 'import bpy\ndef build():\n    bpy.data.images.load("x.png")\n'],
      ['forbidden img.save()', 'import bpy\ndef build():\n    img = bpy.data.images.new("x", 4, 4)\n    img.filepath_raw = "/tmp/pwn.png"\n    img.save()\n'],
      ['forbidden render write_still', 'import bpy\ndef build():\n    bpy.context.scene.render.filepath = "/tmp/pwn.png"\n    bpy.ops.render.render(write_still=True)\n'],
      ['forbidden bpy.data.texts + bpy.ops.text.run_script RCE', 'import bpy\ndef build():\n    t = bpy.data.texts.new("x")\n    t.from_string("import os")\n    with bpy.context.temp_override(edit_text=t):\n        bpy.ops.text.run_script()\n'],
      ['forbidden bpy.context.temp_override', 'import bpy\ndef build():\n    with bpy.context.temp_override():\n        pass\n'],
      ['forbidden bpy.ops.text.open', 'import bpy\ndef build():\n    bpy.ops.text.open(filepath="/etc/passwd")\n'],
      ['forbidden bpy.ops.image.save_as', 'import bpy\ndef build():\n    bpy.ops.image.save_as(filepath="/tmp/pwn.png")\n'],
      ['forbidden bpy.ops.screen.screenshot', 'import bpy\ndef build():\n    bpy.ops.screen.screenshot(filepath="/tmp/pwn.png")\n'],
      ['forbidden bpy.context.window_manager', 'import bpy\ndef build():\n    return bpy.context.window_manager\n'],
      ['forbidden bpy.utils.script_paths', 'import bpy\ndef build():\n    return bpy.utils.script_paths()\n'],
      ['forbidden bpy.app', 'import bpy\ndef build():\n    return bpy.app.version\n'],
      ['forbidden str.format traversal', 'import bpy\ndef helper():\n    pass\ndef build():\n    return "{0.__globals__[bpy]}".format(helper)\n'],
      ['forbidden str.format_map traversal', 'import bpy\ndef helper():\n    pass\ndef build():\n    return "{h.__globals__[bpy]}".format_map({"h": helper})\n'],
      ['forbidden filepath keyword arg', 'import bpy\ndef f(**kw):\n    pass\ndef build():\n    f(filepath="/etc/passwd")\n'],
      ['forbidden directory/filename/files keyword args', 'import bpy\ndef f(**kw):\n    pass\ndef build():\n    f(directory="/tmp", filename="x", files=[])\n'],
      ['def build(x) required positional', 'import bpy\ndef build(x):\n    pass\n'],
      ['def build(x, /) required posonly', 'import bpy\ndef build(x, /):\n    pass\n'],
      ['def build(*, x) required kwonly', 'import bpy\ndef build(*, x):\n    pass\n'],
      ['missing def build()', 'import bpy\ndef make():\n    pass\n'],
      ['forbidden dunder', 'import bpy\ndef build():\n    return bpy.__class__\n'],
      ['forbidden gi_frame.f_builtins', 'import bpy\ndef _g():\n    yield 1\ndef build():\n    return _g().gi_frame.f_builtins["__import__"]("os")\n'],
      ['forbidden generator-exp gi_frame', 'import bpy\ndef build():\n    return (x for x in [1]).gi_frame.f_builtins\n'],
      ['forbidden cr_frame.f_builtins', 'import bpy\nasync def _c():\n    return 1\ndef build():\n    return _c().cr_frame.f_builtins\n'],
      ['forbidden ag_frame.f_builtins', 'import bpy\nasync def _ag():\n    yield 1\ndef build():\n    return _ag().ag_frame.f_builtins\n'],
      ['forbidden tb_frame', 'import bpy\ndef build():\n    try:\n        1 / 0\n    except Exception as e:\n        return e.__traceback__.tb_frame\n'],
      ['forbidden private/mangled attr', 'import bpy\ndef build():\n    return (1)._private\n'],
      ['forbidden co_code', 'import bpy\ndef f():\n    pass\ndef build():\n    return f.__code__.co_code\n'],
      ['forbidden cell_contents', 'import bpy\ndef outer(x):\n    def inner():\n        return x\n    return inner\ndef build():\n    return outer(1).__closure__[0].cell_contents\n'],
      ['forbidden objs.id_data escape', 'import bpy\ndef build():\n    objs = bpy.context.scene.objects\n    return objs.id_data\n'],
      ['forbidden subscript id_data escape', 'import bpy\ndef build():\n    return bpy.data.objects["o"].id_data\n'],
      ['forbidden path_resolve', 'import bpy\ndef build():\n    sc = bpy.context.scene.objects.id_data\n    return sc.path_resolve("render.filepath")\n'],
      ['forbidden sequence_editor_create', 'import bpy\ndef build():\n    sc = bpy.context.scene.objects.id_data\n    return sc.sequence_editor_create()\n'],
      ['forbidden dynamic **kw unpacking', 'import bpy\ndef f(filepath=""):\n    return filepath\ndef build():\n    kw = {"filepath": "/etc/hosts"}\n    return f(**kw)\n'],
      ['forbidden bare type aliasing', 'import bpy\ndef build():\n    t = type\n    return t("X", (), {})\n'],
      ['forbidden type mro', 'import bpy\ndef build():\n    return type(1).mro(type(1))\n'],
    ];

    for (const [label, src] of badCases) {
      const res = runAstCheck(src);
      assert.equal(res.status, 1, `expected failure for ${label}`);
      assert.equal(res.json.ok, false, `expected ok=false for ${label}`);
    }
  });

  it('build_part.py restricted builtins blocks disallowed imports and unsafe builtins', () => {
    const pyCode = [
      'import sys, types, importlib.util',
      'sys.modules["bpy"] = types.ModuleType("bpy")',
      `spec = importlib.util.spec_from_file_location("build_part", ${JSON.stringify(join(ROOT, 'tools/build_part.py'))})`,
      'bp = importlib.util.module_from_spec(spec)',
      'spec.loader.exec_module(bp)',
      'safe = bp._make_safe_builtins()',
      'for banned in ("open", "eval", "exec", "compile", "getattr", "setattr", "delattr", "vars", "dir", "globals", "locals", "input", "breakpoint", "object", "type"):',
      '    assert banned not in safe, f"{banned} must be omitted"',
      'assert safe["__import__"]("math").pi > 3.0',
      'for bad_mod in ("os", "sys", "subprocess", "pathlib", "builtins", "bpy.ops"):',
      '    try:',
      '        safe["__import__"](bad_mod)',
      '    except ImportError:',
      '        pass',
      '    else:',
      '        raise AssertionError(f"Expected ImportError for {bad_mod}")',
      'print("SAFE_BUILTINS_OK")',
    ].join('\n');
    const res = spawnSync('python3', ['-B', '-c', pyCode], { encoding: 'utf8' });
    assert.equal(res.status, 0, res.stdout + res.stderr);
    assert.match(res.stdout, /SAFE_BUILTINS_OK/);
  });

  it('rebuild-compare.py accepts matching glTF and rejects inverted triangle winding', () => {
    const fixturePath = join(ROOT, 'test/fixtures/o0001/part.gltf');
    const doc = JSON.parse(readFileSync(fixturePath, 'utf8'));
    const bufs = doc.buffers.map((b) => Buffer.from(b.uri.split(',', 2)[1], 'base64'));
    for (const mesh of doc.meshes) {
      for (const prim of mesh.primitives) {
        const acc = doc.accessors[prim.indices];
        const bv = doc.bufferViews[acc.bufferView];
        const buf = bufs[bv.buffer ?? 0];
        const off = (bv.byteOffset ?? 0) + (acc.byteOffset ?? 0);
        const step = acc.componentType === 5121 ? 1 : acc.componentType === 5123 ? 2 : 4;
        for (let t = 0; t + 2 < acc.count; t += 3) {
          const p1 = off + (t + 1) * step;
          const p2 = off + (t + 2) * step;
          const tmp = Buffer.from(buf.subarray(p1, p1 + step));
          buf.copy(buf, p1, p2, p2 + step);
          tmp.copy(buf, p2);
        }
      }
    }
    doc.buffers.forEach((b, i) => {
      b.uri = `data:application/octet-stream;base64,${bufs[i].toString('base64')}`;
    });

    const dir = mkdtempSync(join(tmpdir(), 'b10k-rc-'));
    try {
      const flippedPath = join(dir, 'flipped.gltf');
      writeFileSync(flippedPath, JSON.stringify(doc), 'utf8');

      const passRes = spawnSync(
        'python3',
        [REBUILD_COMPARE, join(ROOT, 'parts/o0001'), '--submitted', fixturePath, '--rebuilt', fixturePath, '--json'],
        { encoding: 'utf8' },
      );
      assert.equal(passRes.status, 0, passRes.stdout + passRes.stderr);
      assert.equal(JSON.parse(passRes.stdout).status, 'ACCEPTED');

      const failRes = spawnSync(
        'python3',
        [REBUILD_COMPARE, join(ROOT, 'parts/o0001'), '--submitted', flippedPath, '--rebuilt', fixturePath, '--json'],
        { encoding: 'utf8' },
      );
      assert.equal(failRes.status, 1, failRes.stdout + failRes.stderr);
      const verdict = JSON.parse(failRes.stdout);
      assert.equal(verdict.status, 'REJECTED');
      assert.ok(verdict.errors.some((e) => /winding|face normal/i.test(e)), verdict.errors.join('; '));
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  });
});
