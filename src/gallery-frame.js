// Camera framing for the gallery. Pure: positions in, a camera pose out.

// Frame the liveliest corner of the hall: the built object with the most built neighbours,
// together with those neighbours. built: [{ x, z, height }] in metres.
// Returns { pos: [x, y, z], target: [x, y, z] }, or null when nothing is built yet.
export function frameBuilt(built, aspect = 16 / 9, fovDeg = 42, reach = 8) {
  const items = (built ?? []).filter((b) => Number.isFinite(b?.x) && Number.isFinite(b?.z));
  if (items.length === 0) return null;
  let best = null;
  for (const a of items) {
    const group = items.filter((b) => Math.hypot(b.x - a.x, b.z - a.z) <= reach);
    if (!best || group.length > best.length) best = group;
  }
  let minX = Infinity; let maxX = -Infinity; let minZ = Infinity; let maxZ = -Infinity; let maxH = 0;
  for (const b of best) {
    minX = Math.min(minX, b.x); maxX = Math.max(maxX, b.x);
    minZ = Math.min(minZ, b.z); maxZ = Math.max(maxZ, b.z);
    maxH = Math.max(maxH, Number.isFinite(b.height) ? b.height : 1);
  }
  const cx = (minX + maxX) / 2;
  const cz = (minZ + maxZ) / 2;
  const a = Number.isFinite(aspect) && aspect > 0 ? aspect : 16 / 9;
  const tanV = Math.tan((fovDeg * Math.PI) / 360);
  const tanFit = Math.min(tanV, tanV * a);
  const radius = Math.max(Math.hypot(maxX - minX, maxZ - minZ) / 2 + 1.1, maxH * 0.75 + 0.5);
  const dist = Math.min(40, Math.max(3.6, (radius / tanFit) * 1.05));
  // look from the hall centre side so the wall is behind the objects, never the camera
  const towardCentre = Math.hypot(cx, cz) > 0.5 ? [-cx / Math.hypot(cx, cz), -cz / Math.hypot(cx, cz)] : [0, 1];
  const side = [-towardCentre[1], towardCentre[0]];
  const dir = [towardCentre[0] * 0.86 + side[0] * 0.34, 0.4, towardCentre[1] * 0.86 + side[1] * 0.34];
  const len = Math.hypot(dir[0], dir[1], dir[2]);
  const target = [cx, maxH * 0.45, cz];
  return {
    pos: [target[0] + (dir[0] / len) * dist, target[1] + (dir[1] / len) * dist, target[2] + (dir[2] / len) * dist],
    target,
  };
}

// A human-scale entrance view, leaving room for the plinth and wider objects on phones.
export function portrait({ x, z, height }, aspect) {
  const h = Math.max(.55, height);
  const distance = Math.max(1.9, 2.42 * h, 1.5 / Math.max(.4, aspect));
  const side = x < 0 ? -1 : 1;
  return {
    pos: [x + side * distance * .54, h * .48 + distance * .28, z + (z <= 0 ? 1 : -1) * distance * .8],
    target: [x, h * .385, z],
  };
}
