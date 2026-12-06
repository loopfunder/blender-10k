#!/usr/bin/env node
// Runs Tier-1 (local.mjs + ast-check.py) and Tier-2 (rebuild-compare.py under Blender 5.3.0)
// across all built parts under parts/o*/.
import { execFileSync } from 'node:child_process';
import { existsSync, readdirSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = resolve(fileURLToPath(new URL('../../', import.meta.url)));
const partsDir = join(ROOT, 'parts');
const dirs = readdirSync(partsDir)
  .filter((name) => /^o\d{4,5}$/.test(name))
  .sort();

if (!dirs.length) {
  console.error('No built parts found under parts/');
  process.exit(1);
}

let passed = 0;
for (const id of dirs) {
  const slotRel = `parts/${id}`;
  const buildPy = join(partsDir, id, 'build.py');
  if (!existsSync(buildPy)) {
    console.error(`FAIL ${id}: missing build.py`);
    process.exit(1);
  }
  execFileSync(process.execPath, [join(ROOT, 'tools/desk-check/local.mjs'), slotRel], {
    cwd: ROOT,
    stdio: 'inherit',
  });
  execFileSync('python3', [join(ROOT, 'tools/desk-check/ast-check.py'), buildPy], {
    cwd: ROOT,
    stdio: 'inherit',
  });
  execFileSync('python3', [join(ROOT, 'tools/desk-check/rebuild-compare.py'), slotRel], {
    cwd: ROOT,
    stdio: 'inherit',
  });
  passed++;
}

console.log(`TIER-2 VERIFY OK: ${passed}/${dirs.length} parts passed local.mjs, ast-check.py, and rebuild-compare.py`);
