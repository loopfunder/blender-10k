// Build catalog.json: one deterministic list of every built piece and where to fetch it.
//
//   node tools/registry/build-parts-index.mjs          (first: refreshes parts/index.json)
//   node tools/remix/build-formats.mjs --out _site
//   node tools/remix/build-catalog.mjs --site _site --out _site/catalog.json
//
// Options: --index <path> (default parts/index.json), --commit <sha> (default git HEAD),
// --base <url> (default the Pages site), --served gltf,glb (formats the site serves),
// --check (exit 1 if --out differs from what would be written).
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { pieceIds } from './build-formats.mjs';
import { gitCommit, PROJECT_SLUG, PROJECT_TITLE, REPO_URL, round, sceneBounds, sha256, SITE_BASE, stableStringify } from './lib.mjs';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));

export const FORMATS = {
  gltf: { media_type: 'model/gltf+json', note: 'glTF 2.0 JSON, buffers and textures embedded as base64 data URIs' },
  glb: { media_type: 'model/gltf-binary', note: 'the same glTF 2.0 content packed into one binary file' },
  usdz: { media_type: 'model/vnd.usdz+zip', note: 'Universal Scene Description for Apple platforms (RealityKit, SceneKit, Quick Look), textures packed inside' },
};

export const CREDIT_LINE = `3D objects from ${PROJECT_TITLE} (Loopfunder) by their credited makers, CC0-1.0.`;

function fileEntry(path, abs, served, baseUrl) {
  const buf = readFileSync(abs);
  return { path, url: served ? `${baseUrl}${path}` : undefined, bytes: buf.length, sha256: sha256(buf) };
}

export function buildCatalog({ root = ROOT, index, siteDir, commit, baseUrl = SITE_BASE, served = ['gltf', 'glb'], releaseRoot }) {
  if (!index) throw new Error('index is required');
  if (!/^[0-9a-f]{40}$/.test(commit ?? '')) throw new Error('commit must be a full 40-character sha');
  const built = index.items.filter((item) => item.built).sort((a, b) => (a.id < b.id ? -1 : 1));
  const onDisk = pieceIds(root);
  const listed = built.map((item) => item.id);
  if (onDisk.join(',') !== listed.join(',')) {
    throw new Error(`parts/index.json is stale (lists ${listed.length} built, parts/ holds ${onDisk.length}): run node tools/registry/build-parts-index.mjs first`);
  }

  const pieces = built.map((item) => {
    const meta = JSON.parse(readFileSync(join(root, 'parts', item.id, 'part.json'), 'utf8'));
    const gltfText = readFileSync(join(root, 'parts', item.id, 'part.gltf'), 'utf8');
    const bounds = sceneBounds(JSON.parse(gltfText));
    const files = {};
    for (const fmt of Object.keys(FORMATS)) {
      const path = `parts/${item.id}/part.${fmt}`;
      const candidates = [siteDir && join(siteDir, path), fmt === 'gltf' && join(root, path)].filter(Boolean);
      const abs = candidates.find((p) => existsSync(p));
      if (abs) files[fmt] = fileEntry(path, abs, served.includes(fmt), baseUrl);
    }
    if (!files.gltf || !files.glb) throw new Error(`${item.id}: missing ${files.gltf ? 'part.glb (run build-formats first)' : 'part.gltf'}`);
    const photo = typeof item.preview === 'string' && item.preview.startsWith('shots/') && existsSync(join(root, item.preview))
      ? fileEntry(item.preview, join(root, item.preview), true, baseUrl) : undefined;
    const maker = item.builder ?? null;
    return {
      id: item.id,
      title: meta.title,
      note: meta.note,
      category: item.category,
      maker,
      licence: meta.licence,
      credit: `${meta.title} by ${maker ?? 'Loopfunder contributors'}, ${PROJECT_TITLE}, ${meta.licence}`,
      size_m: bounds.size.map((v) => round(v)),
      triangles: item.geometry?.triangles,
      tool: `${meta.tool} ${meta.tool_version}`,
      files,
      thumbnail: photo,
    };
  });

  const formats = {};
  for (const [fmt, info] of Object.entries(FORMATS)) {
    const present = pieces.some((p) => p.files[fmt]);
    formats[fmt] = { ...info, served: present && served.includes(fmt), present };
    if (present && !served.includes(fmt)) formats[fmt].where = 'in the release zip only, at the listed path';
  }

  return {
    schema: 'loopfunder-catalog-v1',
    project: { slug: PROJECT_SLUG, title: PROJECT_TITLE, site: baseUrl },
    commit,
    base_url: baseUrl,
    release_root: releaseRoot,
    licence: {
      assets: 'CC0-1.0',
      code: 'Apache-2.0',
      summary: 'Every piece is CC0-1.0 public domain: use, change and sell it with no conditions. Credit is optional; a suggested line is given.',
      credit_line: CREDIT_LINE,
    },
    conventions: { units: 'metres', up_axis: '+Y', ground: 'base rests on Y = 0', origin: 'centred on X = 0, Z = 0' },
    counts: { pieces: pieces.length, slots: index.counts?.total ?? index.items.length },
    formats,
    links: {
      catalog: `${baseUrl}catalog.json`,
      use: `${baseUrl}use.txt`,
      release: `${REPO_URL}/releases/latest`,
      repo: REPO_URL,
      issues: `${REPO_URL}/issues/new`,
    },
    pieces,
  };
}

export const catalogText = (catalog) => stableStringify(catalog);

// `parts/index.json` built with --local (or from a shallow clone) credits every piece to the
// placeholder "contributor" instead of the maker's handle. Return the ids that carry it.
export const PLACEHOLDER_MAKERS = new Set(['contributor', null, undefined, '']);
export function placeholderMakers(catalog) {
  return catalog.pieces.filter((p) => PLACEHOLDER_MAKERS.has(p.maker)).map((p) => p.id).sort();
}

export function warnPlaceholderMakers(catalog) {
  const ids = placeholderMakers(catalog);
  if (ids.length === 0) return;
  const text = `MAKERS MISSING: ${ids.join(', ')} credited to a placeholder, not a handle. ` +
    'Rebuild parts/index.json with node tools/registry/build-parts-index.mjs (no --local) in a full git clone.';
  console.error(process.env.GITHUB_ACTIONS ? `::warning::${text}` : `\n*** ${text} ***\n`);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const argv = process.argv.slice(2);
  const opt = (name, fallback) => { const i = argv.indexOf(name); return i >= 0 ? argv[i + 1] : fallback; };
  try {
    const index = JSON.parse(readFileSync(resolve(opt('--index', join(ROOT, 'parts/index.json'))), 'utf8'));
    const out = resolve(opt('--out', join(ROOT, 'catalog.json')));
    const catalog = buildCatalog({
      index,
      siteDir: resolve(opt('--site', join(ROOT, 'dist/formats'))),
      commit: opt('--commit', gitCommit(ROOT)),
      baseUrl: opt('--base', SITE_BASE),
      served: opt('--served', 'gltf,glb').split(','),
    });
    warnPlaceholderMakers(catalog);
    const text = catalogText(catalog);
    if (argv.includes('--check')) {
      const current = existsSync(out) ? readFileSync(out, 'utf8') : '';
      if (current !== text) throw new Error(`${out} is not current: rebuild it`);
      console.log(`CATALOG CURRENT: ${out}`);
    } else {
      writeFileSync(out, text);
      console.log(`CATALOG OK: ${JSON.parse(text).counts.pieces} pieces into ${out}`);
    }
  } catch (error) {
    console.error(`CATALOG FAILED: ${error.message}`);
    process.exitCode = 1;
  }
}
