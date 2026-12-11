import * as THREE from '../vendor/three.mjs';

// Batch repeated details by material and geometry. Dimensions and pivots are in metres.
function atelier() {
  const root = new THREE.Group();
  const batches = new Map();
  const transform = new THREE.Object3D();
  const cube = new THREE.BoxGeometry();
  function place(material, x, y, z, w, h, d, yaw = 0, roll = 0, geometry = cube, pitch = 0) {
    if (!batches.has(material)) batches.set(material, new Map());
    const shapes = batches.get(material);
    if (!shapes.has(geometry)) shapes.set(geometry, []);
    transform.position.set(x, y, z);
    transform.rotation.set(pitch, yaw, roll, 'YXZ');
    transform.scale.set(w, h, d);
    transform.updateMatrix();
    shapes.get(geometry).push(transform.matrix.clone());
  }
  function finish() {
    for (const [mat, shapes] of batches) {
      for (const [geo, matrices] of shapes) {
        const batch = new THREE.InstancedMesh(geo, mat, matrices.length);
        matrices.forEach((matrix, index) => batch.setMatrixAt(index, matrix));
        batch.receiveShadow = !mat.isMeshBasicMaterial;
        batch.castShadow = !!mat.userData.casts;
        root.add(batch);
      }
    }
    return root;
  }
  const surface = (color, metalness = 0.06, roughness = 0.68, casts = false) =>
    new THREE.MeshStandardMaterial({ color, metalness, roughness, userData: { casts } });
  const luminous = (color) => new THREE.MeshBasicMaterial({ color, toneMapped: false });
  return { root, place, finish, surface, luminous };
}

// Procedural alternating oak block tile with fine grain and a brass keyline.
export function parquet(canvas = document.createElement('canvas')) {
  const size = 512;
  canvas.width = canvas.height = size;
  const context = canvas.getContext('2d');
  const image = context.createImageData(size, size);
  const pixels = image.data;
  let seed = 31;
  for (let y = 0; y < size; y++)
    for (let x = 0; x < size; x++) {
      const i = (y * size + x) * 4;
      const u = x % 256,
        v = y % 256;
      const vertical = x < 256 === y < 256;
      const a = vertical ? u : v,
        b = vertical ? v : u;
      const band = a % 32;
      const grain = a + 1.6 * Math.sin(0.056 * a + 0.032 * b) + Math.sin(0.24 * a + 0.01 * b);
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      const value =
        4 * Math.sin(1.5 * grain) +
        6 * Math.sin(0.46 * grain) +
        9 * (seed / 4294967296 - 0.5) +
        7 * Math.sin(3.54 * Math.floor(a / 32)) +
        (vertical ? 6 : 0);
      const line = u < 2 || v < 2;
      const seam = band === 0 || b === 255;
      pixels[i] = line ? 187 : seam ? 32 : 91 + value;
      pixels[i + 1] = line ? 128 : seam ? 23 : 56 + 0.8 * value;
      pixels[i + 2] = line ? 59 : seam ? 18 : 38 + 0.6 * value;
      pixels[i + 3] = 255;
    }
  context.putImageData(image, 0, 0);
  const map = new THREE.CanvasTexture(canvas);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(14, 14);
  map.anisotropy = 4;
  map.generateMipmaps = true;
  map.needsUpdate = true;
  return map;
}

export function buildScenery() {
  const { place, finish, surface, luminous } = atelier();
  // Recessed arched windows, fluted bays and a continuous brass picture rail.
  const limestone = surface(0xb59674);
  const oak = surface(0x56311f);
  const reveal = surface(0x173a3b);
  const gold = surface(0xda9b4e, 0.75, 0.28);
  const opal = luminous(0xfff1cd);
  const skylight = luminous(0xffd592);
  const arch = new THREE.RingGeometry(1.42, 1.65, 36, 1, 0, Math.PI);
  const fan = new THREE.RingGeometry(0.001, 1.42, 36, 1, 0, Math.PI);
  const globe = new THREE.SphereGeometry(0.5, 16, 12);
  for (let wall = 0; wall < 4; wall++) {
    const a = (wall * Math.PI) / 2;
    const bay = (mat, x, y, z, w, h, d, roll = 0, geo) =>
      place(
        mat,
        Math.cos(a) * x + Math.sin(a) * z,
        y,
        Math.cos(a) * z - Math.sin(a) * x,
        w,
        h,
        d,
        a,
        roll,
        geo,
      );
    bay(reveal, 0, 3.35, -20.1, 40.4, 7.5, 0.24);
    bay(oak, 0, 0.36, -19.86, 40, 1.4, 0.28);
    for (let n = -9; n < 9; n++) {
      const x = (n + 0.5) * 2.2;
      bay(reveal, x, 0.4, -19.71, 1.89, 0.88, 0.04);
      for (const side of [-1, 1]) {
        bay(gold, x, 0.4 + 0.36 * side, -19.675, 1.77, 0.018, 0.022);
        bay(gold, x + 0.87 * side, 0.4, -19.675, 0.018, 0.73, 0.022);
      }
      bay(gold, x, 0.4, -19.65, 0.14, 0.14, 0.03, Math.PI / 4);
    }
    for (const y of [0, 1.06, 6.58, 7.05]) bay(gold, 0, y, -19.66, 40, 0.055, 0.2);
    bay(limestone, 0, 6.82, -19.86, 40, 0.32, 0.48);
    for (let i = -4; i <= 4; i++) {
      const x = i * 4.4;
      bay(opal, x, 2.9, -19.93, 2.84, 3.6, 0.04);
      bay(skylight, x, 4.7, -19.9, 1, 1, 1, 0, fan);
      bay(limestone, x, 4.7, -19.84, 1, 1, 1, 0, arch);
      for (let j = -2; j <= 2; j++) {
        const theta = (j * Math.PI) / 6;
        bay(oak, x - 0.7 * Math.sin(theta), 4.7 + 0.7 * Math.cos(theta), -19.77, 0.036, 1.44, 0.04, theta);
      }
      for (const dx of [-1.52, -0.5, 0.5, 1.52]) bay(oak, x + dx, 2.88, -19.8, 0.075, 3.65, 0.1);
      for (const y of [2.12, 3.36, 4.68]) bay(oak, x, y, -19.78, 2.98, 0.06, 0.1);
      for (let j = -3; j <= 3; j++) bay(limestone, x + 2.2 + j * 0.084, 3, -19.66, 0.055, 6.88, 0.32);
      bay(gold, x + 2.2, 2.75, -19.37, 0.15, 0.87, 0.25);
      bay(opal, x + 2.2, 3.22, -19.23, 0.42, 0.42, 0.42, 0, globe);
    }
  }
  // A cutaway roof keeps the plan view unobstructed. Slats cast bands of sunlight.
  const fins = surface(0x855638, 0.1, 0.62, true);
  for (let n = 0; n < 40; n++) {
    const x = n - 19.5;
    place(fins, x, 7.2, -18, 0.28, 0.32, 4);
    place(fins, x, 7.2, 18, 0.28, 0.32, 4);
  }
  return finish();
}
