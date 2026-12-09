import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { chmodSync, existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { buildIndexData } from '../tools/registry/registry-format.mjs';
import { gltfToGlb, loadDeskCredits, parseGlb, sceneBounds, stableStringify, SITE_BASE } from '../tools/remix/lib.mjs';
import { buildFormats } from '../tools/remix/build-formats.mjs';
import { buildCatalog, catalogText, placeholderMakers } from '../tools/remix/build-catalog.mjs';
import { buildRelease, readZipEntries } from '../tools/remix/build-release.mjs';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const sha = (buf) => createHash('sha256').update(buf).digest('hex');
const INDEX = buildIndexData(ROOT, { local: true });
const BUILT = INDEX.items.filter((item) => item.built).map((item) => item.id);
const COMMIT = '0123456789abcdef0123456789abcdef01234567';

// Contributors adding a brand-new slot cannot edit protected desk/credits.json pre-merge;
// supply a deterministic test handle for any built slot not yet recorded in desk/credits.json.
const REAL_CREDITS = loadDeskCredits(ROOT);
const TEST_CREDITS_DIR = mkdtempSync(join(tmpdir(), 'remix-credits-'));
const TEST_CREDITS_PATH = join(TEST_CREDITS_DIR, 'credits.json');
const mergedCreditsItems = {};
for (const [id, entry] of REAL_CREDITS.entries()) {
  mergedCreditsItems[id] = { maker: entry.maker, makers: entry.makers ?? [entry.maker] };
}
for (const id of BUILT) {
  if (!mergedCreditsItems[id]) {
    mergedCreditsItems[id] = { maker: '~preview-builder', makers: ['~preview-builder'] };
  }
}
writeFileSync(
  TEST_CREDITS_PATH,
  JSON.stringify({ schema: 'loopfunder-desk-credits-v1', slug: 'blender-10k', items: mergedCreditsItems }, null, 2),
);
process.on('exit', () => { try { rmSync(TEST_CREDITS_DIR, { recursive: true, force: true }); } catch {} });

function tiny() {
  // One triangle, one embedded image (a 1x1 PNG), two buffers, odd lengths.
  const pos = Buffer.from(new Float32Array([0, 0, 0, 1, 0, 0, 0, 2, 0]).buffer);
  const idx = Buffer.from(new Uint16Array([0, 1, 2]).buffer); // 6 bytes, forces padding
  const png = Buffer.from('89504e470d0a1a0a0000000d4948445200000001000000010806000000' +
    '1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082', 'hex');
  const uri = (b, m) => `data:${m};base64,${b.toString('base64')}`;
  return {
    asset: { version: '2.0' },
    extensionsUsed: ['KHR_materials_clearcoat'],
    scene: 0,
    scenes: [{ nodes: [0] }],
    nodes: [{ mesh: 0, translation: [0, 0, 0.5] }],
    meshes: [{ primitives: [{ attributes: { POSITION: 0 }, indices: 1, material: 0 }] }],
    materials: [{ pbrMetallicRoughness: { baseColorTexture: { index: 0 } }, extensions: { KHR_materials_clearcoat: { clearcoatFactor: 1 } } }],
    textures: [{ source: 0 }],
    images: [{ uri: uri(png, 'image/png') }],
    accessors: [
      { bufferView: 0, componentType: 5126, count: 3, type: 'VEC3', min: [0, 0, 0], max: [1, 2, 0] },
      { bufferView: 1, componentType: 5123, count: 3, type: 'SCALAR' },
    ],
    bufferViews: [
      { buffer: 0, byteOffset: 0, byteLength: pos.length },
      { buffer: 1, byteOffset: 0, byteLength: idx.length },
    ],
    buffers: [
      { byteLength: pos.length, uri: uri(pos, 'application/octet-stream') },
      { byteLength: idx.length, uri: uri(idx, 'application/octet-stream') },
    ],
    _raw: { pos, idx, png },
  };
}

function viewBytes(gltf, bin, viewIndex, decoded) {
  const view = gltf.bufferViews[viewIndex];
  const source = decoded ? decoded[view.buffer] : bin;
  return source.subarray(view.byteOffset ?? 0, (view.byteOffset ?? 0) + view.byteLength);
}

function decodeBuffers(gltf) {
  return gltf.buffers.map((b) => Buffer.from(b.uri.slice(b.uri.indexOf(',') + 1), 'base64'));
}

describe('remix kit: glTF to GLB', () => {
  it('packs embedded buffers and images into one aligned binary chunk', () => {
    const src = tiny();
    const { _raw, ...gltf } = src;
    const glb = gltfToGlb(gltf);
    assert.equal(glb.subarray(0, 4).toString('latin1'), 'glTF');
    assert.equal(glb.readUInt32LE(4), 2);
    assert.equal(glb.readUInt32LE(8), glb.length);
    assert.equal(glb.length % 4, 0);
    const { json, bin } = parseGlb(glb);
    assert.equal(json.buffers.length, 1);
    assert.equal(json.buffers[0].uri, undefined);
    assert.equal(json.buffers[0].byteLength, bin.length);
    assert.doesNotMatch(JSON.stringify(json), /data:/);
    assert.equal(json.images[0].uri, undefined);
    assert.equal(json.images[0].mimeType, 'image/png');
    assert.deepEqual(viewBytes(json, bin, json.images[0].bufferView), _raw.png);
    assert.deepEqual(viewBytes(json, bin, json.accessors[0].bufferView), _raw.pos);
    assert.deepEqual(viewBytes(json, bin, json.accessors[1].bufferView), _raw.idx);
    for (const view of json.bufferViews) assert.equal((view.byteOffset ?? 0) % 4, 0);
    assert.deepEqual(json.extensionsUsed, ['KHR_materials_clearcoat']);
    assert.deepEqual(gltfToGlb(gltf), glb, 'same input gives the same bytes');
  });

  it('keeps every accessor and image byte of the real pieces', () => {
    for (const id of BUILT) {
      const gltf = JSON.parse(readFileSync(join(ROOT, 'parts', id, 'part.gltf'), 'utf8'));
      const decoded = decodeBuffers(gltf);
      const { json, bin } = parseGlb(gltfToGlb(gltf));
      assert.equal(json.accessors.length, gltf.accessors.length);
      gltf.accessors.forEach((a, i) => {
        assert.deepEqual(viewBytes(json, bin, json.accessors[i].bufferView), viewBytes(gltf, null, a.bufferView, decoded), `${id} accessor ${i}`);
      });
      (gltf.images ?? []).forEach((img, i) => {
        const want = img.uri ? Buffer.from(img.uri.slice(img.uri.indexOf(',') + 1), 'base64') : viewBytes(gltf, null, img.bufferView, decoded);
        assert.deepEqual(viewBytes(json, bin, json.images[i].bufferView), want, `${id} image ${i}`);
      });
    }
  });
});

describe('remix kit: bounds from accessors', () => {
  it('applies node transforms', () => {
    const { _raw, ...gltf } = tiny();
    const b = sceneBounds(gltf);
    assert.deepEqual(b.min, [0, 0, 0.5]);
    assert.deepEqual(b.max, [1, 2, 0.5]);
  });

  it('matches the desk check bounds of the real pieces to the millimetre', () => {
    for (const item of INDEX.items.filter((i) => i.built)) {
      const gltf = JSON.parse(readFileSync(join(ROOT, 'parts', item.id, 'part.gltf'), 'utf8'));
      const b = sceneBounds(gltf);
      for (let axis = 0; axis < 3; axis++) {
        assert.ok(Math.abs(b.size[axis] - item.geometry.bounds.extent[axis]) < 0.001, `${item.id} axis ${axis}`);
      }
    }
  });
});

describe('remix kit: catalogue', () => {
  const out = mkdtempSync(join(tmpdir(), 'remix-site-'));
  buildFormats({ root: ROOT, outDir: out, ids: BUILT, usdz: false });

  it('lists only built pieces with absolute URLs, sizes and matching hashes', () => {
    const catalog = buildCatalog({ root: ROOT, index: INDEX, siteDir: out, commit: COMMIT, creditsPath: TEST_CREDITS_PATH });
    assert.equal(catalog.schema, 'loopfunder-catalog-v1');
    assert.equal(catalog.project.slug, 'blender-10k');
    assert.equal(catalog.commit, COMMIT);
    assert.equal(catalog.counts.pieces, BUILT.length);
    assert.equal(catalog.counts.slots, 100);
    assert.deepEqual(catalog.pieces.map((p) => p.id), [...BUILT].sort());
    assert.equal(catalog.links.use, `${SITE_BASE}use.txt`);
    assert.match(catalog.links.repo, /^https:\/\/github\.com\/loopfunder\/blender-10k$/);
    for (const piece of catalog.pieces) {
      const item = INDEX.items.find((i) => i.id === piece.id);
      assert.equal(piece.title, item.part.title);
      assert.equal(piece.note, item.part.note);
      assert.equal(piece.category, item.category);
      assert.equal(piece.maker, mergedCreditsItems[piece.id]?.maker ?? item.builder);
      assert.equal(piece.licence, 'CC0-1.0');
      assert.equal(piece.size_m.length, 3);
      assert.deepEqual(Object.keys(piece.files).sort(), ['glb', 'gltf'], 'no USDZ unless produced');
      const shotPath = join(ROOT, 'shots', 'parts', `${piece.id}.jpg`);
      const thumbPath = join(ROOT, 'thumbs', `${piece.id}.svg`);
      if (existsSync(shotPath)) {
        const shotBuf = readFileSync(shotPath);
        assert.equal(piece.thumbnail.path, `shots/parts/${piece.id}.jpg`);
        assert.equal(piece.thumbnail.url, `${SITE_BASE}shots/parts/${piece.id}.jpg`);
        assert.equal(piece.thumbnail.media_type, 'image/jpeg');
        assert.equal(piece.thumbnail.bytes, shotBuf.length);
        assert.equal(piece.thumbnail.sha256, sha(shotBuf));
      } else if (existsSync(thumbPath)) {
        const thumbBuf = readFileSync(thumbPath);
        assert.equal(piece.thumbnail.path, `thumbs/${piece.id}.svg`);
        assert.equal(piece.thumbnail.url, `${SITE_BASE}thumbs/${piece.id}.svg`);
        assert.equal(piece.thumbnail.media_type, 'image/svg+xml');
        assert.equal(piece.thumbnail.bytes, thumbBuf.length);
        assert.equal(piece.thumbnail.sha256, sha(thumbBuf));
      } else {
        assert.equal(piece.thumbnail, undefined);
      }
      for (const [fmt, file] of Object.entries(piece.files)) {
        assert.equal(file.url, `${SITE_BASE}${file.path}`);
        assert.equal(file.path, `parts/${piece.id}/part.${fmt}`);
        const buf = readFileSync(join(fmt === 'gltf' ? ROOT : out, file.path));
        assert.equal(file.bytes, buf.length);
        assert.equal(file.sha256, sha(buf));
      }
    }
  });

  it('serialises deterministically with sorted keys and no clock time', () => {
    const a = catalogText(buildCatalog({ root: ROOT, index: INDEX, siteDir: out, commit: COMMIT, creditsPath: TEST_CREDITS_PATH }));
    const b = catalogText(buildCatalog({ root: ROOT, index: INDEX, siteDir: out, commit: COMMIT, creditsPath: TEST_CREDITS_PATH }));
    assert.equal(a, b);
    assert.equal(a, stableStringify(JSON.parse(a)));
    assert.doesNotMatch(a, /\d{4}-\d\d-\d\dT\d\d:\d\d/);
  });

  it('lists a USDZ only when one is present, and gives it no URL when the site does not serve it', () => {
    const fake = mkdtempSync(join(tmpdir(), 'remix-usdz-'));
    buildFormats({ root: ROOT, outDir: fake, ids: BUILT, usdz: false });
    const usdz = Buffer.from('not really usdz');
    writeFileSync(join(fake, 'parts', BUILT[0], 'part.usdz'), usdz);
    const catalog = buildCatalog({ root: ROOT, index: INDEX, siteDir: fake, commit: COMMIT, served: ['gltf', 'glb'], creditsPath: TEST_CREDITS_PATH });
    const file = catalog.pieces.find((p) => p.id === BUILT[0]).files.usdz;
    assert.equal(catalog.pieces.filter((p) => p.files.usdz).length, 1);
    assert.equal(file.sha256, sha(usdz));
    assert.equal(file.url, undefined);
    assert.equal(catalog.formats.usdz.served, false);
    rmSync(fake, { recursive: true, force: true });
  });

  it('refuses a stale index that misses a built piece', () => {
    const stale = { ...INDEX, items: INDEX.items.map((i) => ({ ...i, built: false })) };
    assert.throws(() => buildCatalog({ root: ROOT, index: stale, siteDir: out, commit: COMMIT }), /stale/);
  });
});

describe('remix kit: use.txt', () => {
  const text = readFileSync(join(ROOT, 'use.txt'), 'utf8');

  it('points at the catalogue and names every glTF extension the real files use', () => {
    assert.ok(text.includes(`${SITE_BASE}catalog.json`));
    const used = new Set();
    for (const id of BUILT) {
      const gltf = JSON.parse(readFileSync(join(ROOT, 'parts', id, 'part.gltf'), 'utf8'));
      for (const ext of gltf.extensionsUsed ?? []) used.add(ext);
    }
    for (const ext of used) assert.ok(text.includes(ext), ext);
    for (const word of ['metres', 'Y up', 'Y = 0', 'GLTFLoader', 'RealityKit', 'SceneKit', 'USDZ', 'CC0', 'open an issue']) {
      assert.ok(text.includes(word), word);
    }
  });

  it('follows the project wording rules (no vendor or model names, no money talk, no exclamation in prose)', () => {
    assert.doesNotMatch(text, /\b(?:openai|anthropic|claude|chatgpt|gpt-4|gpt-5|gemini|llama|sonnet|opus|haiku|deepseek|mistral|qwen|codex)\b/i);
    assert.doesNotMatch(text, /\btokens?\b/i);
    assert.doesNotMatch(text, /\b(?:bounty|bounties|prize|prizes|payout|cash|usd|\$\d)\b/i);
    for (const line of text.split('\n').filter((l) => !l.startsWith('    '))) assert.equal(line.includes('!'), false, line);
  });

  it('is linked from the README', () => {
    const readme = readFileSync(join(ROOT, 'README.md'), 'utf8');
    assert.match(readme, /## Use these objects/);
    assert.ok(readme.includes(`${SITE_BASE}use.txt`));
    assert.ok(readme.includes(`${SITE_BASE}catalog.json`));
  });
});

describe('remix kit: release zip', () => {
  it('bundles every piece in each format with the catalogue, licences and credits, byte for byte the same twice', async () => {
    const dir = mkdtempSync(join(tmpdir(), 'remix-release-'));
    const a = await buildRelease({ root: ROOT, index: INDEX, outDir: dir, commit: COMMIT, usdz: false, creditsPath: TEST_CREDITS_PATH });
    const bytesA = readFileSync(a.zipPath);
    const b = await buildRelease({ root: ROOT, index: INDEX, outDir: dir, commit: COMMIT, usdz: false, creditsPath: TEST_CREDITS_PATH });
    assert.deepEqual(readFileSync(b.zipPath), bytesA);
    assert.match(a.zipPath, /blender-10k-0123456789ab\.zip$/);
    const entries = readZipEntries(bytesA);
    const names = entries.map((e) => e.name);
    const top = 'blender-10k-0123456789ab/';
    for (const f of ['catalog.json', 'use.txt', 'LICENSE', 'LICENSE-ASSETS', 'CREDITS.txt']) assert.ok(names.includes(top + f), f);
    for (const id of BUILT) {
      for (const f of ['part.gltf', 'part.json', 'part.glb']) assert.ok(names.includes(`${top}parts/${id}/${f}`), `${id} ${f}`);
    }
    const catalogEntry = entries.find((e) => e.name === `${top}catalog.json`);
    const catalog = JSON.parse(catalogEntry.data.toString('utf8'));
    for (const piece of catalog.pieces) {
      for (const file of Object.values(piece.files)) {
        const entry = entries.find((e) => e.name === top + file.path);
        assert.ok(entry, file.path);
        assert.equal(sha(entry.data), file.sha256, file.path);
      }
    }
    const credits = entries.find((e) => e.name === `${top}CREDITS.txt`).data.toString('utf8');
    for (const item of INDEX.items.filter((i) => i.built)) assert.ok(credits.includes(item.part.title));
    rmSync(dir, { recursive: true, force: true });
  });

  it('keeps everything under one top folder that the catalogue names as release_root', async () => {
    const dir = mkdtempSync(join(tmpdir(), 'remix-root-'));
    const { zipPath } = await buildRelease({ root: ROOT, index: INDEX, outDir: dir, commit: COMMIT, usdz: false, creditsPath: TEST_CREDITS_PATH });
    const entries = readZipEntries(readFileSync(zipPath));
    const catalog = JSON.parse(entries.find((e) => e.name.endsWith('/catalog.json')).data.toString('utf8'));
    assert.equal(catalog.release_root, 'blender-10k-0123456789ab/');
    for (const e of entries) assert.ok(e.name.startsWith(catalog.release_root), e.name);
    for (const piece of catalog.pieces) {
      for (const file of Object.values(piece.files)) assert.ok(entries.some((e) => e.name === catalog.release_root + file.path), file.path);
    }
    const use = readFileSync(join(ROOT, 'use.txt'), 'utf8');
    assert.ok(use.includes('release_root'));
    assert.ok(use.includes('blender-10k-<commit>/'));
    assert.ok(use.includes('part.json'));
    rmSync(dir, { recursive: true, force: true });
  });

  it('hashes the exact USDZ files it packs, even when every export differs', async () => {
    const dir = mkdtempSync(join(tmpdir(), 'remix-usdz-'));
    // A stand-in for Blender that writes different bytes on every run, as real exports do.
    const stub = join(dir, 'fake-blender');
    writeFileSync(stub, '#!/bin/sh\nfor last; do :; done\nhead -c 256 /dev/urandom > "$last"\n');
    chmodSync(stub, 0o755);
    const seen = [];
    for (let run = 0; run < 2; run++) {
      const { zipPath } = await buildRelease({ root: ROOT, index: INDEX, outDir: join(dir, String(run)), commit: COMMIT, usdz: true, blender: stub, creditsPath: TEST_CREDITS_PATH });
      const entries = readZipEntries(readFileSync(zipPath));
      const catalog = JSON.parse(entries.find((e) => e.name.endsWith('/catalog.json')).data.toString('utf8'));
      for (const piece of catalog.pieces) {
        const file = piece.files.usdz;
        assert.ok(file, `${piece.id} usdz listed`);
        assert.equal(file.url, undefined);
        assert.equal(sha(entries.find((e) => e.name === catalog.release_root + file.path).data), file.sha256);
      }
      seen.push(catalog.pieces[0].files.usdz.sha256);
    }
    assert.notEqual(seen[0], seen[1], 'the stub really produced different files');
    assert.match(readFileSync(join(ROOT, 'use.txt'), 'utf8'), /usdz sha256 is valid only\s+for the release it came with/);
    rmSync(dir, { recursive: true, force: true });
  });
});

describe('remix kit: maker credit', () => {
  it('uses verified Desk credit handles and refuses placeholder makers', () => {
    const out = mkdtempSync(join(tmpdir(), 'remix-makers-'));
    buildFormats({ root: ROOT, outDir: out, ids: BUILT, usdz: false });
    const catalog = buildCatalog({ root: ROOT, index: INDEX, siteDir: out, commit: COMMIT, creditsPath: TEST_CREDITS_PATH });
    assert.deepEqual(placeholderMakers(catalog), []);
    for (const [id, entry] of REAL_CREDITS.entries()) {
      assert.ok(entry.maker && entry.maker !== 'contributor', `${id}: desk/credits.json must not hold placeholder maker`);
    }
    const unnamed = { ...INDEX, items: INDEX.items.map((i) => (i.built ? { ...i, builder: 'contributor' } : i)) };
    assert.throws(
      () => buildCatalog({ root: ROOT, index: unnamed, siteDir: out, commit: COMMIT, credits: new Map() }),
      /placeholder/,
    );
    rmSync(out, { recursive: true, force: true });
  });

  it('fetches Desk credits and builds the CI index without --local', () => {
    const wf = readFileSync(join(ROOT, '.github/workflows/main.yml'), 'utf8');
    assert.match(wf, /node tools\/remix\/fetch-desk-credits\.mjs/);
    assert.match(wf, /node tools\/registry\/build-parts-index\.mjs/);
    assert.doesNotMatch(wf, /build-parts-index\.mjs --local/);
  });
});

describe('remix kit: wiring', () => {
  it('publishes the catalogue, use.txt and GLB files from the Pages workflow', () => {
    const wf = readFileSync(join(ROOT, '.github/workflows/main.yml'), 'utf8');
    assert.match(wf, /node tools\/remix\/build-formats\.mjs --out _site/);
    assert.match(wf, /node tools\/remix\/build-catalog\.mjs --site _site --credits _site\/credits\.json --out _site\/catalog\.json/);
    assert.match(wf, /cp [^\n]*\buse\.txt\b/);
    const pkg = JSON.parse(readFileSync(join(ROOT, 'package.json'), 'utf8'));
    assert.match(pkg.scripts.test, /test\/\*\.test\.mjs/);
  });

  it('adds nothing generated under parts/', () => {
    for (const id of readdirSync(join(ROOT, 'parts')).filter((n) => /^o\d+$/.test(n))) {
      assert.deepEqual(readdirSync(join(ROOT, 'parts', id)).sort(), ['build.py', 'part.gltf', 'part.json']);
    }
    assert.equal(existsSync(join(ROOT, 'catalog.json')) && !readFileSync(join(ROOT, '.gitignore'), 'utf8').includes('/catalog.json'), false);
  });
});
