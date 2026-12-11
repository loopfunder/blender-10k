import test from 'node:test';
import assert from 'node:assert/strict';
import * as frame from '../src/gallery-frame.js';

test('opening portrait gives a small object at least half the frame height and stays in the hall', () => {
  const pose = frame.portrait?.({ x: -15.3, z: -15.3, height: 1 }, 1.5);
  assert.ok(pose);
  const d = Math.hypot(...pose.pos.map((n, i) => n - pose.target[i]));
  assert.ok(d > 1 && d < 2.6 && pose.pos[2] > -15.3);
  assert.ok(frame.portrait({ x: 0, z: 0, height: 1 }, 0.5).pos[2] > 2);
});
