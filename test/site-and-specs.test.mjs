import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { activityState, claimUrl, PROJECT_SLUG, slotLabel } from '../src/activity.js';
import { makeReplay, replayFrame } from '../src/replay.js';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const FORBIDDEN_AI_RE = /\b(?:openai|anthropic|claude|chatgpt|gpt-4|gpt-5|gemini|llama|sonnet|opus|haiku|deepseek|mistral|qwen|codex)\b/i;
const FORBIDDEN_TOKEN_RE = /\btokens?\b/i;
const FORBIDDEN_MONEY_RE = /\b(?:bounty|bounties|prize|prizes|payout|cash|usd|\$\d)\b/i;

describe('Opening 100 CC0 object tickets contract (desk/items/o0001..o0100)', () => {
  const itemsDir = join(ROOT, 'desk/items');
  const files = readdirSync(itemsDir).filter((f) => /^o\d{4,5}\.json$/.test(f)).sort();

  it('contains 100 tickets with Rung 1 bundle slot_kind, detail contract, and CC0 wording', () => {
    assert.equal(files.length, 100);
    for (const file of files) {
      const item = JSON.parse(readFileSync(join(itemsDir, file), 'utf8'));
      assert.equal(item.slot_kind, 'bundle');
      assert.equal(item.slot_path, `parts/${item.item_id}`);
      assert.ok(['light effort', 'standard effort', 'heavy effort'].includes(item.detail.effort.label));
      assert.ok(item.detail.needs.some((n) => /CC0-1\.0/i.test(n)));
      assert.match(item.brief, /Your name on the object you sculpted/i);
    }
  });
});

describe('Wording hard rules across site, docs, and tickets', () => {
  const checkedPaths = [
    'index.html',
    'README.md',
    'CONTRIBUTING.md',
    'SECURITY.md',
    'docs/FORMAT.md',
    'docs/QUALITY.md',
    'desk/words.json',
    ...readdirSync(join(ROOT, 'desk/items')).filter((f) => f.endsWith('.json')).map((f) => `desk/items/${f}`),
  ];

  it('contains no AI vendor/model names, no word token, no money/prize wording, and no exclamation marks', () => {
    for (const rel of checkedPaths) {
      const text = readFileSync(join(ROOT, rel), 'utf8');
      assert.equal(FORBIDDEN_AI_RE.test(text), false, `${rel} mentions forbidden AI vendor/model name`);
      assert.equal(FORBIDDEN_TOKEN_RE.test(text), false, `${rel} contains forbidden word 'token'`);
      assert.equal(FORBIDDEN_MONEY_RE.test(text), false, `${rel} implies money or prizes`);
      const stripped = rel === 'index.html' ? text.replace(/^<!doctype html>/i, '') : text;
      assert.equal(stripped.includes('!'), false, `${rel} contains an exclamation mark`);
    }
  });
});

describe('Static site, live view, and replay modules', () => {
  it('uses vendored Three.js, zero innerHTML, and valid activity/replay modules', () => {
    const html = readFileSync(join(ROOT, 'index.html'), 'utf8');
    assert.doesNotMatch(html, /https?:\/\/[^"']*(?:cdn|unpkg|jsdelivr|googleapis|cdnjs)/i);
    assert.equal(existsSync(join(ROOT, 'vendor/three.mjs')), true);
    for (const file of readdirSync(join(ROOT, 'src')).filter((f) => f.endsWith('.js'))) {
      const code = readFileSync(join(ROOT, 'src', file), 'utf8');
      assert.equal(/\.innerHTML\b/.test(code), false, `src/${file} must not use innerHTML`);
    }
    assert.equal(PROJECT_SLUG, 'blender-10k');
    assert.equal(claimUrl('o0007'), 'https://loopfunder.com/help-build/blender-10k?claim=o0007');
    const st = activityState(null, { cursor: 'c1', live: [{ item_id: 'o0007', state: 'claimed', handle: '~leo', since: '2026-12-02T22:00:00Z' }], events: [] });
    assert.equal(slotLabel(st.live.get('o0007')), 'Claimed by ~leo');

    const index = JSON.parse(readFileSync(join(ROOT, 'parts/index.json'), 'utf8'));
    assert.equal(index.counts.total, 100);
    assert.equal(index.counts.built + index.counts.open, 100);
    const rep = makeReplay(index.items);
    assert.equal(rep.events.length, index.counts.built);
    assert.equal(replayFrame(rep, Math.min(2, rep.events.length)).ids.size, Math.min(2, rep.events.length));
  });
});
