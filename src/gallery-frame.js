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

// Front three-quarter angles in each piece's local coordinates, in degrees.
// Clock faces and lenses need a different view from open bowls and record players.
const views = {
  o0002: [59, 18], o0003: [62, 20], o0004: [48, 25], o0005: [-20, 19],
  o0006: [114, 16], o0007: [24, 32], o0010: [31, 13], o0011: [-26, 22],
  o0013: [20, 42], o0014: [-17, 36], o0015: [18, 41], o0017: [144, 15],
  o0025: [28, 18], o0028: [14, 43], o0029: [20, 41], o0032: [42, 17],
  o0058: [-19, 20], o0088: [30, 17],
};

export function frameExhibit(item, aspect, fovDeg = 42) {
  const { position: [px, py, pz], rotation_y_deg = 0 } = item.street_placement;
  const bounds = item.geometry?.bounds;
  const [fw, fd] = item.footprint_m;
  const [w, h, d] = bounds?.extent ?? [fw, item.max_height_m, fd];
  const [cx, cy, cz] = bounds ? bounds.min.map((v, i) => (v + bounds.max[i]) / 2) : [0, h / 2, 0];
  const rad = Math.PI / 180;
  const rot = rotation_y_deg * rad;
  const target = [px + cx * Math.cos(rot) + cz * Math.sin(rot), py + cy, pz + cz * Math.cos(rot) - cx * Math.sin(rot)];
  const [yaw, elevation] = views[item.id] ?? [24, h < Math.max(w, d) * 0.55 ? 38 : 21];
  const theta = yaw * rad, pitch = elevation * rad;
  const sin = Math.sin(theta), cos = Math.cos(theta);
  const up = Math.sin(pitch), level = Math.cos(pitch);

  // Fit the nearest and farthest corners in perspective on both axes, even on phones.
  const tanY = Math.tan(fovDeg * rad / 2) * 0.88;
  const tanX = tanY * aspect;
  let distance = 0.32;
  for (const x of [-w / 2, w / 2]) for (const y of [-h / 2, h / 2]) for (const z of [-d / 2, d / 2]) {
    const forward = x * sin + z * cos;
    const depth = forward * level + y * up;
    const halfWidth = Math.abs(x * cos - z * sin);
    const halfHeight = Math.abs(y * level - forward * up);
    distance = Math.max(distance, depth + Math.max(halfWidth / tanX, halfHeight / tanY));
  }
  const direction = [level * Math.sin(theta + rot), up, level * Math.cos(theta + rot)];
  return { target, pos: target.map((v, i) => v + direction[i] * distance) };
}
