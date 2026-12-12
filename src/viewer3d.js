// Interactive Three.js 3D viewer for Ten Thousand Blender Objects (architectural design museum).
import { buildScenery, parquet, labels } from './scenery.js';
import * as THREE from '../vendor/three.mjs';
import { detectBrowserDevice, renderCaps } from './gpu-budget.js';
import { createPieceStreamer, viewFromCamera } from './piece-streamer.js';
import { declutterPlates } from './plate-layout.js';
import { frameBuilt, frameExhibit } from './gallery-frame.js';
import { createSiteMarkers } from './site-markers.js';

const TIER_COLORS = {
  starter: 0x2c6e5a,
  standard: 0x9b5c22,
  showcase: 0x6f3255,
};

const PRESETS = {
  market: { pos: [-11.5, 4.2, 11.2], target: [0.2, 1.4, -0.3] },
  north: { pos: [-3.0, 2.4, 2.4], target: [-1.2, 1.5, -4.0] },
  south: { pos: [-2.5, 2.8, -3.5], target: [0.2, 1.8, 4.2] },
  overview: { pos: [0.0, 24.0, 28.0], target: [0.0, 0.5, 0.0] },
};

const FLOOR_Y = -0.34;
const PLINTH_HEIGHT = 0.34;

function buildMuseumSoftboxEnvironment(renderer) {
  const pmrem = new THREE.PMREMGenerator(renderer);
  const envScene = new THREE.Scene();
  envScene.background = new THREE.Color(0xe6dfd3);

  // Subtle warm architectural museum shell (plaster walls + warm travertine floor bounce)
  const room = new THREE.Mesh(
    new THREE.BoxGeometry(28, 16, 28),
    new THREE.MeshBasicMaterial({ color: new THREE.Color().setRGB(0.72, 0.68, 0.61), side: THREE.BackSide }),
  );
  envScene.add(room);

  // Coffered overhead architectural museum softbox diffusers
  const softboxMat = new THREE.MeshBasicMaterial({
    color: new THREE.Color().setRGB(4.4, 4.15, 3.75),
    side: THREE.DoubleSide,
  });
  for (const sx of [-6.5, 0, 6.5]) {
    for (const sz of [-5.5, 5.5]) {
      const panel = new THREE.Mesh(new THREE.PlaneGeometry(4.6, 8.2), softboxMat);
      panel.position.set(sx, 7.6, sz);
      panel.rotation.x = Math.PI / 2;
      envScene.add(panel);
    }
  }

  // Warm key architectural bounce wall on the right
  const warmStrip = new THREE.Mesh(
    new THREE.PlaneGeometry(18, 6.5),
    new THREE.MeshBasicMaterial({ color: new THREE.Color().setRGB(2.9, 2.45, 1.88), side: THREE.DoubleSide }),
  );
  warmStrip.position.set(13.4, 1.8, 2.0);
  warmStrip.rotation.y = -Math.PI / 2;
  envScene.add(warmStrip);

  // Cool daylight north-gallery window strip on the opposite wall for crisp specular contrast
  const coolWindow = new THREE.Mesh(
    new THREE.PlaneGeometry(18, 7.5),
    new THREE.MeshBasicMaterial({ color: new THREE.Color().setRGB(1.9, 2.2, 2.65), side: THREE.DoubleSide }),
  );
  coolWindow.position.set(-13.4, 2.2, -2.0);
  coolWindow.rotation.y = Math.PI / 2;
  envScene.add(coolWindow);

  // Dark bronze gallery floor shadow band to anchor metallic lower reflections
  const floorBounce = new THREE.Mesh(
    new THREE.PlaneGeometry(26, 26),
    new THREE.MeshBasicMaterial({ color: new THREE.Color().setRGB(0.32, 0.29, 0.25), side: THREE.DoubleSide }),
  );
  floorBounce.position.set(0, -7.6, 0);
  floorBounce.rotation.x = -Math.PI / 2;
  envScene.add(floorBounce);

  const rt = pmrem.fromScene(envScene, 0.035);
  envScene.traverse((obj) => {
    if (obj.isMesh) {
      obj.geometry?.dispose();
      obj.material?.dispose();
    }
  });
  pmrem.dispose();
  return rt;
}

function createGalleryBackdrop() {
  return new THREE.Mesh(
    new THREE.SphereGeometry(180, 32, 20),
    new THREE.ShaderMaterial({
      uniforms: {
        uTop: { value: new THREE.Color(0xf6f1e8) },
        uHorizon: { value: new THREE.Color(0xe7dfd1) },
        uBottom: { value: new THREE.Color(0xd5cbb9) },
      },
      vertexShader: `
        varying vec3 vDir;
        void main() {
          vDir = normalize(position);
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        uniform vec3 uTop;
        uniform vec3 uHorizon;
        uniform vec3 uBottom;
        varying vec3 vDir;
        void main() {
          float y = vDir.y;
          vec3 col = y >= 0.0
            ? mix(uHorizon, uTop, smoothstep(0.0, 0.65, y))
            : mix(uHorizon, uBottom, smoothstep(0.0, 0.45, -y));
          gl_FragColor = vec4(col, 1.0);
        }
      `,
      side: THREE.BackSide,
      depthWrite: false,
    }),
  );
}

function createTravertineFloorTexture() {
  if (typeof document === 'undefined') return null;
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 256;
  const ctx = c.getContext('2d');
  if (!ctx) return null;

  ctx.fillStyle = '#e5ddd0';
  ctx.fillRect(0, 0, 256, 256);

  // Subtle travertine mineral veins
  for (let i = 0; i < 42; i++) {
    const y = (i * 19) % 256;
    ctx.fillStyle = i % 2 === 0 ? 'rgba(205, 194, 176, 0.24)' : 'rgba(250, 246, 238, 0.26)';
    ctx.fillRect(0, y, 256, 2 + (i % 3));
  }

  // Architectural honed stone tile grid seams
  ctx.strokeStyle = 'rgba(164, 152, 134, 0.42)';
  ctx.lineWidth = 2;
  ctx.strokeRect(1, 1, 126, 126);
  ctx.strokeRect(129, 1, 126, 126);
  ctx.strokeRect(1, 129, 126, 126);
  ctx.strokeRect(129, 129, 126, 126);

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(14, 14);
  return tex;
}

export function createStreetViewer({ container, plateLayer, onSelect }) {
  const scene = new THREE.Scene();
  const hall = buildScenery();
  const exhibits = labels();
  scene.add(hall);
  scene.background = new THREE.Color(0xeae3d6);
  scene.fog = new THREE.Fog(0xffdfb3, 7, 56);

  const camera = new THREE.PerspectiveCamera(42, 16 / 9, 0.1, 400);
  const caps = renderCaps(detectBrowserDevice());
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(caps.pixelRatio);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.91;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  container.appendChild(renderer.domElement);

  const envRT = buildMuseumSoftboxEnvironment(renderer);
  scene.environment = envRT.texture;
  scene.environmentIntensity = 0.51;

  // Warm architectural design-museum lighting: overhead softbox key + warm gallery bounce + north skylight rim
  const hemi = new THREE.HemisphereLight(0xfcf7ee, 0x8797a3, 0.56);
  scene.add(hemi);

  const sun = new THREE.DirectionalLight(0xffdfac, 3.3);
  sun.position.set(-17, 19, -8);
  sun.castShadow = true;
  sun.shadow.mapSize.set(caps.shadowMapSize, caps.shadowMapSize);
  sun.shadow.camera.near = 4;
  sun.shadow.camera.far = 78;
  sun.shadow.camera.left = -24;
  sun.shadow.camera.right = 24;
  sun.shadow.camera.top = 24;
  sun.shadow.camera.bottom = -24;
  sun.shadow.bias = -0.00025;
  sun.shadow.normalBias = 0.018;
  sun.shadow.radius = caps.softShadows ? 2.0 : 1;
  scene.add(sun);

  const galleryBounce = new THREE.DirectionalLight(0xffe8c8, 0.58);
  galleryBounce.position.set(-16, 10, -14);
  scene.add(galleryBounce);

  const skylightRim = new THREE.DirectionalLight(0xd9e8fa, 0.42);
  skylightRim.position.set(-12, 18, 16);
  scene.add(skylightRim);

  const sky = createGalleryBackdrop();
  scene.add(sky);
  function setEvening(evening) {
    hall.userData.lighting(evening);
    sky.material.uniforms.uTop.value.setHex(evening ? 0x111935 : 0xf6f1e8);
    sky.material.uniforms.uHorizon.value.setHex(evening ? 0x46355c : 0xe7dfd1);
    sun.color.setHex(evening ? 0xffb868 : 0xffdfac);
    sun.intensity = evening ? 1.15 : 3.3;
    hemi.intensity = evening ? .21 : .56;
    skylightRim.color.setHex(evening ? 0x90bfff : 0xd9e8fa);
    skylightRim.intensity = evening ? 1.73 : .42;
    scene.environmentIntensity = evening ? .32 : .51;
  }

  // Honed travertine gallery floor + subtle bronze inlay border framing the 10x10 plinth hall
  const floorTex = createTravertineFloorTexture();
  const floorMat = new THREE.MeshStandardMaterial({
    color: floorTex ? 0xffffff : 0xe6dfd0,
    map: floorTex,
    roughness: 0.78,
    metalness: 0.04,
    envMapIntensity: 0.75,
  });
  const borderMat = new THREE.MeshStandardMaterial({
    color: 0xffffff,
    map: parquet(),
    roughness: 0.48,
    metalness: 0.08,
    envMapIntensity: 0.85,
  });
  const bronzeTrimMat = new THREE.MeshStandardMaterial({
    color: 0x6b5c47,
    roughness: 0.36,
    metalness: 0.74,
    envMapIntensity: 1.15,
  });

  const floor = new THREE.Mesh(new THREE.BoxGeometry(56, 0.3, 56), floorMat);
  floor.position.set(0, FLOOR_Y - 0.15, 0);
  floor.receiveShadow = true;
  scene.add(floor);

  const border = new THREE.Mesh(new THREE.BoxGeometry(38.6, 0.04, 38.6), borderMat);
  border.position.set(0, FLOOR_Y + 0.01, 0);
  border.receiveShadow = true;
  scene.add(border);

  // Subtle recessed bronze gallery perimeter trim strips
  for (const [w, d, x, z] of [
    [38.8, 0.08, 0, -19.34],
    [38.8, 0.08, 0, 19.34],
    [0.08, 38.8, -19.34, 0],
    [0.08, 38.8, 19.34, 0],
  ]) {
    const strip = new THREE.Mesh(new THREE.BoxGeometry(w, 0.045, d), bronzeTrimMat);
    strip.position.set(x, FLOOR_Y + 0.012, z);
    strip.receiveShadow = true;
    scene.add(strip);
  }

  // Shared materials for museum plinths (flush top at Y = 0.0 so objects rest cleanly on top)
  const builtPlinthMat = new THREE.MeshStandardMaterial({ color: 0xeee1c5, map: floorTex, roughness: 0.56, metalness: 0.04, envMapIntensity: 0.9 });
  const openPlinthMat = new THREE.MeshStandardMaterial({ color: 0x485254, roughness: 0.76, metalness: 0.02, envMapIntensity: 0.65 });
  const revealMat = new THREE.MeshStandardMaterial({ color: 0x3b352d, roughness: 0.6, metalness: 0.35 });

  // All plinths and open-slot outlines are scaled copies of one shared box and outline.
  const markers = createSiteMarkers({
    floorY: FLOOR_Y,
    plinthHeight: PLINTH_HEIGHT,
    builtMat: builtPlinthMat,
    openMat: openPlinthMat,
    revealMat,
    trimMat: bronzeTrimMat,
  });

  let mode = 'orbit';
  const target = new THREE.Vector3(...PRESETS.market.target);
  let sphRadius = 16.5;
  let sphTheta = Math.atan2(PRESETS.market.pos[0] - target.x, PRESETS.market.pos[2] - target.z);
  let sphPhi = Math.acos(THREE.MathUtils.clamp((PRESETS.market.pos[1] - target.y) / sphRadius, -0.98, 0.98));

  const walkPos = new THREE.Vector3(-12.0, 1.65, 0.0);
  let walkYaw = Math.PI * 0.5;
  let walkPitch = 0.02;

  const builtGroups = new Map();
  const openWireframes = new Map();
  const plateEls = new Map();
  const plateSizes = new Map();
  const pickTargets = [];
  const keys = new Set();
  let builtItems = [];
  let framing = null;
  let selectedId = null;

  // Objects stream in and out of GPU memory by distance; far ones show a plain block on their plinth.
  const streamer = createPieceStreamer({
    caps: { ...caps, maxAnisotropy: Math.min(caps.maxAnisotropy, renderer.capabilities.getMaxAnisotropy()) },
    proxyColor: 0xc9c0b0,
  });
  if (typeof window !== 'undefined') window.__gpuBudget = () => streamer.stats();
  const walkLook = new THREE.Vector3();

  function pickedId(obj) {
    for (let o = obj; o; o = o.parent) if (o.userData?.id) return o.userData.id;
    return null;
  }

  function syncCamera() {
    // Keep the hall clear when pulling back above its ceiling.
    scene.fog.near = mode === 'orbit' ? Math.max(7, sphRadius - 14) : 7;
    scene.fog.far = scene.fog.near + 49;
    if (mode === 'orbit') {
      const sinP = Math.sin(sphPhi);
      camera.position.set(
        target.x + sphRadius * sinP * Math.sin(sphTheta),
        Math.max(0.12, target.y + sphRadius * Math.cos(sphPhi)),
        target.z + sphRadius * sinP * Math.cos(sphTheta),
      );
      camera.lookAt(target);
    } else {
      camera.position.copy(walkPos);
      const look = new THREE.Vector3(
        walkPos.x + Math.sin(walkYaw) * Math.cos(walkPitch) * 10,
        walkPos.y + Math.sin(walkPitch) * 10,
        walkPos.z + Math.cos(walkYaw) * Math.cos(walkPitch) * 10,
      );
      camera.lookAt(look);
    }
  }

  function resize() {
    const w = container.clientWidth || 320;
    const h = Math.max(320, container.clientHeight);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h, false);
    if (mode === 'orbit' && framing) frame(framing);
  }

  function makePlate(item) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'maker-plate';
    btn.dataset.id = item.id;
    const t = document.createElement('span');
    t.className = 'plate-title';
    t.textContent = `${item.id.toUpperCase()} · ${item.part?.title ?? item.title}`;
    const m = document.createElement('span');
    m.className = 'plate-maker';
    m.textContent = item.builder ? `by ${item.builder}` : 'Seed';
    btn.append(t, m);
    btn.addEventListener('click', () => {
      selectItem(item.id);
      onSelect?.(item.id);
    });
    plateLayer.appendChild(btn);
    return btn;
  }

  function selectItem(id) {
    selectedId = id;
    for (const [k, el] of plateEls.entries()) el.classList.toggle('is-selected', k === id);
    for (const [k, wf] of openWireframes.entries()) wf.material.opacity = k === id ? 0.95 : 0.09;
  }

  async function loadIndex(index, initialId) {
    for (const item of index.items) {
      const [px, py, pz] = item.street_placement.position;
      const rotY = ((item.street_placement.rotation_y_deg ?? 0) * Math.PI) / 180;
      const [fw, fd] = item.footprint_m;
      const isBuilt = Boolean(item.built && item.part?.gltfUrl);

      scene.add(markers.plinth(px, pz, fw, fd, isBuilt));

      if (isBuilt) {
        if (builtGroups.has(item.id)) continue;
        const height = item.geometry?.height_m ?? 2.2;
        const holder = new THREE.Group();
        holder.position.set(px, py, pz);
        holder.rotation.y = rotY;
        holder.userData = { id: item.id, kind: 'built' };
        scene.add(holder);
        pickTargets.push(holder);
        builtGroups.set(item.id, { group: holder, pos: [px, py, pz], height });
        exhibits.mount(scene, item, px, pz, fw, fd);
        plateEls.set(item.id, makePlate(item));
        const extent = item.geometry?.bounds?.extent;
        streamer.add({
          id: item.id,
          url: item.part.gltfUrl,
          holder,
          center: [px, py + height * 0.5, pz],
          radius: Math.max(0.6, height * 0.6),
          proxySize: [(extent?.[0] ?? fw) * 0.9, height * 0.94, (extent?.[2] ?? fd) * 0.9],
        });
      } else {
        const h = item.max_height_m;
        const { line, hit } = markers.openSlot(item.id, px, pz, fw, h, fd, {
          color: TIER_COLORS[item.tier] ?? 0x2c6e5a,
          opacity: item.id === selectedId ? 0.95 : 0.09,
        });
        scene.add(line, hit);
        openWireframes.set(item.id, line);
        pickTargets.push(hit);
      }
    }
    builtItems = index.items.filter((item) => builtGroups.has(item.id));
    const linked = index.items.find((item) => item.id === initialId);
    if (linked) focusProp(linked);
    else focusPreset('market');
    streamer.update(viewFromCamera(camera, target), { force: true });
    await streamer.settle();
  }

  function frame(view) {
    framing = view;
    mode = 'orbit';
    let pose;
    if (view.item) {
      pose = frameExhibit(view.item, camera.aspect, camera.fov);
    } else if (view.group) {
      pose = frameBuilt(view.group, camera.aspect, camera.fov, 5.2);
    } else if (view.name === 'overview') {
      const scale = Math.max(1, 1.07 / camera.aspect);
      pose = { pos: [0, 54 * scale, 18 * scale], target: [0, 0, 0] };
    }
    const p = pose ?? PRESETS[view.name] ?? PRESETS.market;
    target.set(...p.target);
    const off = new THREE.Vector3(...p.pos).sub(target);
    sphRadius = off.length();
    sphTheta = Math.atan2(off.x, off.z);
    sphPhi = Math.acos(THREE.MathUtils.clamp(off.y / sphRadius, -0.98, 0.98));
    syncCamera();
  }

  function focusPreset(name) {
    if (name === 'market' && builtItems.length) return focusProp(builtItems[0]);
    if (name === 'south' || name === 'north') {
      const side = builtItems.filter((item) => (item.street_placement.position[2] > 0) === (name === 'south'));
      // An isolated southern row reads better as a portrait than a view of empty sites.
      if (side.length > 0 && side.length <= 2) {
        const furthest = side.reduce((a, b) =>
          Math.abs(a.street_placement.position[2]) >= Math.abs(b.street_placement.position[2]) ? a : b);
        return focusProp(furthest);
      }
      if (side.length) {
        streamer.setPinned([]);
        const group = side.map((item) => {
          const { pos, height } = builtGroups.get(item.id);
          return { x: pos[0], z: pos[2], height };
        });
        frame({ group });
        return;
      }
    }
    streamer.setPinned([]);
    frame({ name });
  }

  function focusProp(item) {
    streamer.setPinned(builtGroups.has(item.id) ? [item.id] : []);
    frame({ item });
    return item.id;
  }

  function setMode(nextMode) {
    mode = nextMode === 'walk' ? 'walk' : 'orbit';
    if (mode === 'walk') {
      streamer.setPinned([]);
      walkPos.set(-16.8, 1.48, -13.6);
      walkYaw = Math.PI * 0.5;
      walkPitch = 0.02;
    }
    syncCamera();
  }

  function setVisibleIds(visibleSet) {
    for (const [id, entry] of builtGroups.entries()) {
      const show = !visibleSet || visibleSet.has(id);
      entry.group.visible = show;
      const plate = plateEls.get(id);
      if (plate) plate.style.display = show ? '' : 'none';
    }
  }

  function stepWalk(forward, strafe) {
    walkPos.x = THREE.MathUtils.clamp(walkPos.x + Math.sin(walkYaw) * forward + Math.cos(walkYaw) * strafe, -22, 22);
    walkPos.z = THREE.MathUtils.clamp(walkPos.z + Math.cos(walkYaw) * forward - Math.sin(walkYaw) * strafe, -22, 22);
    syncCamera();
  }

  let dragging = false;
  let moved = false;
  let lastX = 0;
  let lastY = 0;
  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();

  renderer.domElement.addEventListener('pointerdown', (e) => {
    dragging = true; moved = false; lastX = e.clientX; lastY = e.clientY;
    renderer.domElement.setPointerCapture(e.pointerId);
  });
  renderer.domElement.addEventListener('pointermove', (e) => {
    if (!dragging) return;
    const dx = e.clientX - lastX;
    const dy = e.clientY - lastY;
    if (Math.hypot(dx, dy) > 3) moved = true;
    lastX = e.clientX; lastY = e.clientY;
    if (mode === 'orbit') {
      framing = null;
      sphTheta -= dx * 0.006;
      sphPhi = THREE.MathUtils.clamp(sphPhi - dy * 0.005, 0.18, Math.PI * 0.48);
    } else {
      walkYaw -= dx * 0.005;
      walkPitch = THREE.MathUtils.clamp(walkPitch - dy * 0.004, -0.4, 0.65);
    }
    syncCamera();
  });
  renderer.domElement.addEventListener('pointercancel', () => { dragging = false; });
  renderer.domElement.addEventListener('pointerup', (e) => {
    dragging = false;
    if (!moved) {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(pickTargets, true);
      const id = hits.length > 0 ? pickedId(hits[0].object) : null;
      if (id) {
        selectItem(id);
        onSelect?.(id);
      }
    }
  });
  renderer.domElement.addEventListener('wheel', (e) => {
    e.preventDefault();
    if (mode === 'orbit') {
      framing = null;
      sphRadius = THREE.MathUtils.clamp(sphRadius * (1 + e.deltaY * 0.0012), 0.28, 120);
      syncCamera();
    } else {
      stepWalk(-Math.sign(e.deltaY) * 1.2, 0);
    }
  }, { passive: false });

  window.addEventListener('keydown', (e) => {
    if (e.target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)) return;
    keys.add(e.code);
  });
  window.addEventListener('keyup', (e) => keys.delete(e.code));
  window.addEventListener('resize', resize);

  const proj = new THREE.Vector3();
  function updatePlates() {
    const w = renderer.domElement.clientWidth;
    const h = renderer.domElement.clientHeight;
    const shown = [];
    for (const [id, entry] of builtGroups.entries()) {
      const el = plateEls.get(id);
      if (!el || !entry.group.visible) continue;
      proj.set(entry.pos[0], entry.height + 0.45, entry.pos[2]).project(camera);
      if (proj.z > 1 || proj.z < -1 || (mode === 'orbit' && framing?.item)) {
        el.style.visibility = 'hidden';
        continue;
      }
      if (!plateSizes.has(id)) plateSizes.set(id, [el.offsetWidth || 180, el.offsetHeight || 42]);
      const [pw, ph] = plateSizes.get(id);
      shown.push({ id, el, x: (proj.x * 0.5 + 0.5) * w, y: (-proj.y * 0.5 + 0.5) * h, w: pw, h: ph, depth: proj.z, pinned: id === selectedId });
    }
    const keep = declutterPlates(shown);
    for (const s of shown) {
      const on = keep.has(s.id) && s.x > s.w/2 && s.x < w-s.w/2 && s.y > s.h && s.y < h && (s.pinned || mode === 'walk' || sphRadius > 6);
      s.el.style.visibility = on ? 'visible' : 'hidden';
      s.el.style.pointerEvents = on ? '' : 'none';
      if (on) s.el.style.transform = `translate(-50%, -100%) translate(${s.x.toFixed(1)}px, ${s.y.toFixed(1)}px)`;
    }
  }

  let raf = 0;
  function tick() {
    if (mode === 'walk') {
      if (keys.has('KeyW') || keys.has('ArrowUp')) stepWalk(0.22, 0);
      if (keys.has('KeyS') || keys.has('ArrowDown')) stepWalk(-0.22, 0);
      if (keys.has('KeyA') || keys.has('ArrowLeft')) stepWalk(0, -0.22);
      if (keys.has('KeyD') || keys.has('ArrowRight')) stepWalk(0, 0.22);
    }
    if (mode === 'orbit') {
      streamer.update(viewFromCamera(camera, target));
    } else {
      walkLook.set(walkPos.x + Math.sin(walkYaw) * 6, walkPos.y, walkPos.z + Math.cos(walkYaw) * 6);
      streamer.update(viewFromCamera(camera, walkLook));
    }
    renderer.render(scene, camera);
    updatePlates();
    raf = requestAnimationFrame(tick);
  }

  resize();
  syncCamera();
  tick();

  return {
    loadIndex,
    setEvening,
    focusPreset,
    focusProp,
    setMode,
    setVisibleIds,
    selectItem,
    stepWalk,
    dispose() {
      cancelAnimationFrame(raf);
      streamer.dispose();
      exhibits.dispose();
      markers.dispose();
      envRT.dispose();
      renderer.dispose();
    },
  };
}
