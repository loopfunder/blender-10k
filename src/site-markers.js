// Plinths, open-slot outlines and their pick boxes for every catalogue slot of the hall.
// Every one of them is a scaled copy of one shared unit box (or its outline), so the hall costs
// the GPU a fixed handful of geometries however many slots the catalogue has, and nothing has to
// be freed when a slot changes state.
import * as THREE from '../vendor/three.mjs';

export function createSiteMarkers({ floorY, plinthHeight, builtMat, openMat, revealMat, trimMat }) {
  const unitBox = new THREE.BoxGeometry(1, 1, 1);
  const unitOutline = new THREE.EdgesGeometry(unitBox);
  const hitMat = new THREE.MeshBasicMaterial({ visible: false });

  function box(mat, w, h, d, x, y, z) {
    const mesh = new THREE.Mesh(unitBox, mat);
    mesh.scale.set(w, h, d);
    mesh.position.set(x, y, z);
    return mesh;
  }

  // Plinth under a slot footprint (fw x fd); its top sits flush at y = floorY + plinthHeight.
  function plinth(px, pz, fw, fd, isBuilt) {
    const g = new THREE.Group();
    const w = Math.max(1.05, fw + 0.28);
    const d = Math.max(1.05, fd + 0.28);
    const toeH = 0.045;
    const bodyH = plinthHeight - toeH;

    const toe = box(revealMat, w - 0.08, toeH, d - 0.08, px, floorY + toeH * 0.5, pz);
    toe.receiveShadow = true;
    g.add(toe);

    const body = box(isBuilt ? builtMat : openMat, w, bodyH, d, px, floorY + toeH + bodyH * 0.5, pz);
    body.castShadow = true;
    body.receiveShadow = true;
    g.add(body);

    if (isBuilt) {
      const collar = box(trimMat, w + 0.015, 0.016, d + 0.015, px, -0.028, pz);
      collar.receiveShadow = true;
      g.add(collar);
    }
    return g;
  }

  // Outline of an open slot plus an invisible box that makes it clickable.
  function openSlot(id, px, pz, fw, h, fd, { color, opacity = 0.45 } = {}) {
    const line = new THREE.LineSegments(
      unitOutline,
      new THREE.LineBasicMaterial({ color, transparent: true, opacity }),
    );
    line.scale.set(fw, h, fd);
    line.position.set(px, h * 0.5, pz);
    const hit = box(hitMat, fw, h, fd, px, h * 0.5, pz);
    hit.userData = { id, kind: 'open' };
    return { line, hit };
  }

  return {
    plinth,
    openSlot,
    geometries: () => [unitBox, unitOutline],
    dispose() {
      unitBox.dispose();
      unitOutline.dispose();
      hitMat.dispose();
    },
  };
}
