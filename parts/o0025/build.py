"""Deterministic Blender 5.3.0 builder for o0025: Mechanical Split-Flap Desk Clock.

Oiled walnut capsule sleeve, brushed aluminium fascia with a recessed graphite
flap chamber, four split-flap numeral modules reading 10:08 on a shared hinge
axle, knurled side setting wheel, rear service plate, and a bent-sheet
cantilever aluminium stand on rubber feet. All textures are generated
procedurally (seamless torus-mapped noise) and baked into image pixels.
"""

import math
import bmesh
import bpy
from mathutils import Matrix, Vector, noise

TAU = math.pi * 2.0

# Housing dimensions (metres, Blender Z-up, front faces -Y)
W = 0.300
H = 0.150
D = 0.120
R = 0.050
WALL = 0.009
FIL = 0.006
CORNER_SEGS = 9
TILT = math.radians(8.0)

# Flap layout
TILE_W = 0.046
FLAP_H = 0.0394
FLAP_T = 0.0025
SPLIT = 0.0006
DIGIT_X = (-0.087, -0.035, 0.035, 0.087)
DIGIT_GLYPH = (0, 1, 1, 2)  # 1, 0, 0, 8 -> reads 10:08
ATLAS_W = 512
ATLAS_H = 256
CELL_W = 128
PX_PER_M = CELL_W / TILE_W


# ---------------------------------------------------------------------------
# Seamless procedural texture helpers
# ---------------------------------------------------------------------------

def _torus(u, v, ru, rv, seed):
    au = TAU * u
    av = TAU * v
    return Vector((ru * math.cos(au) + rv * math.cos(av) + seed,
                   ru * math.sin(au) + seed * 0.61,
                   rv * math.sin(av) - seed * 0.37))


def _tnoise(u, v, ru, rv, seed):
    return noise.noise(_torus(u, v, ru, rv, seed))


def _tfractal(u, v, ru, rv, seed, octaves=3):
    return noise.fractal(_torus(u, v, ru, rv, seed), 0.8, 2.0, octaves)


def _clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else (hi if x > hi else x)


def _normal_from_height(hgrid, w, h, strength):
    px = [0.0] * (w * h * 4)
    for y in range(h):
        ym = ((y - 1) % h) * w
        yp = ((y + 1) % h) * w
        row = y * w
        for x in range(w):
            xm = (x - 1) % w
            xp = (x + 1) % w
            dx = (hgrid[row + xp] - hgrid[row + xm]) * strength
            dy = (hgrid[yp + x] - hgrid[ym + x]) * strength
            inv = 1.0 / math.sqrt(dx * dx + dy * dy + 1.0)
            i = (row + x) * 4
            px[i] = 0.5 - 0.5 * dx * inv
            px[i + 1] = 0.5 - 0.5 * dy * inv
            px[i + 2] = 0.5 + 0.5 * inv
            px[i + 3] = 1.0
    return px


def _make_material(name, w, h, sampler, normal_strength, height_gain,
                   coat=0.0, coat_rough=0.2):
    """sampler(u, v) -> (r, g, b, rough, metal, height)."""
    alb_px = [0.0] * (w * h * 4)
    orm_px = [0.0] * (w * h * 4)
    hgrid = [0.0] * (w * h)
    for y in range(h):
        v = (y + 0.5) / h
        for x in range(w):
            u = (x + 0.5) / w
            r, g, b, rough, metal, hgt = sampler(u, v)
            k = y * w + x
            i = k * 4
            alb_px[i] = _clamp(r)
            alb_px[i + 1] = _clamp(g)
            alb_px[i + 2] = _clamp(b)
            alb_px[i + 3] = 1.0
            orm_px[i] = 1.0
            orm_px[i + 1] = _clamp(rough, 0.04, 0.98)
            orm_px[i + 2] = _clamp(metal)
            orm_px[i + 3] = 1.0
            hgrid[k] = hgt * height_gain
    nrm_px = _normal_from_height(hgrid, w, h, 1.0)

    alb = bpy.data.images.new(name + "_albedo", width=w, height=h, alpha=False)
    orm = bpy.data.images.new(name + "_orm", width=w, height=h, alpha=False)
    orm.colorspace_settings.name = "Non-Color"
    nrm = bpy.data.images.new(name + "_normal", width=w, height=h, alpha=False)
    nrm.colorspace_settings.name = "Non-Color"
    alb.pixels.foreach_set(alb_px)
    orm.pixels.foreach_set(orm_px)
    nrm.pixels.foreach_set(nrm_px)

    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if coat > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = coat_rough
    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.image = alb
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])
    t_orm = nt.nodes.new("ShaderNodeTexImage")
    t_orm.image = orm
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    t_nrm = nt.nodes.new("ShaderNodeTexImage")
    t_nrm.image = nrm
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = normal_strength
    nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _walnut_sampler(u, v):
    warp = 0.030 * _tnoise(u, v, 1.1, 1.6, 3.1) + 0.006 * _tnoise(u, v, 3.0, 9.0, 5.5)
    vv = v + warp
    grain = _tfractal(u, vv, 0.7, 20.0, 7.7, 3)
    band = _tnoise(u, vv, 0.5, 5.0, 12.4)
    pore = _tnoise(u, vv, 5.0, 90.0, 1.9)
    t = _clamp(0.5 + 0.45 * grain + 0.25 * band)
    p = _clamp((pore - 0.35) * 4.0)
    shade = 1.0 - 0.22 * p
    r = (0.251 + 0.265 * t) * shade
    g = (0.128 + 0.130 * t) * shade
    b = (0.072 + 0.078 * t) * shade
    rough = 0.48 - 0.06 * t + 0.12 * p
    return r, g, b, rough, 0.0, 0.07 * grain - 0.16 * p


def _alu_sampler(u, v):
    streak = 0.7 * _tnoise(u, v, 0.8, 55.0, 4.2) + 0.3 * _tnoise(u, v, 2.0, 24.0, 8.8)
    blotch = _tnoise(u, v, 1.5, 1.5, 21.0)
    s = 0.86 + 0.035 * streak + 0.02 * blotch
    rough = 0.30 + 0.035 * streak + 0.02 * blotch
    return s * 0.985, s, s * 1.015, rough, 1.0, 0.14 * streak


def _graphite_sampler(u, v):
    peel = _tfractal(u, v, 6.0, 6.0, 31.0, 3)
    speck = _tnoise(u, v, 25.0, 25.0, 2.4)
    s = 0.15 + 0.02 * peel + (0.03 if speck > 0.5 else 0.0)
    rough = 0.66 + 0.06 * peel
    return s, s * 1.03, s * 1.08, rough, 0.30, 0.5 * peel


def _rubber_sampler(u, v):
    n = _tfractal(u, v, 6.0, 6.0, 44.0, 2)
    s = 0.045 + 0.01 * n
    return s, s, s * 1.04, 0.86 + 0.05 * n, 0.0, n


def _ivory_sampler(u, v):
    n = _tnoise(u, v, 8.0, 8.0, 55.0)
    return 0.86 + 0.02 * n, 0.82 + 0.02 * n, 0.70 + 0.02 * n, 0.36 + 0.04 * n, 0.0, n


# ---------------------------------------------------------------------------
# Numeral atlas for the split flaps
# ---------------------------------------------------------------------------

def _superellipse(cx, cy, a, b, p, n):
    pts = []
    for i in range(n):
        t = TAU * i / n
        c = math.cos(t)
        s = math.sin(t)
        x = a * math.copysign(abs(c) ** (2.0 / p), c)
        y = b * math.copysign(abs(s) ** (2.0 / p), s)
        pts.append((cx + x, cy + y))
    pts.append(pts[0])
    return pts


def _glyph_strokes(g):
    if g == 0:  # "1"
        return [[(7.,-66.),(7.,66.),(-18.,46.)],[(-18.,-66.),(28.,-66.)]]
    if g == 1:  # "0"
        return [_superellipse(0.0, 0.0, 32., 67., 2.86, 56)]
    if g == 2:  # "8"
        return [_superellipse(0.0, 35.0, 24.0, 31.0, 2.3, 44),
                _superellipse(0.0, -32.0, 29.0, 34.0, 2.3, 48)]
    return []


def _seg_dist(px, py, ax, ay, bx, by):
    dx = bx - ax
    dy = by - ay
    L = dx * dx + dy * dy
    t = ((px - ax) * dx + (py - ay) * dy) / L if L > 0.0 else 0.0
    t = _clamp(t)
    ex = ax + dx * t - px
    ey = ay + dy * t - py
    return math.sqrt(ex * ex + ey * ey)


def _flap_material():
    w = ATLAS_W
    h = ATLAS_H
    ink = [0.0] * (w * h)
    stroke_r = 9.6
    for cell in range(4):
        cx = cell * CELL_W + CELL_W * 0.5
        cy = h * 0.5
        segs = []
        for poly in _glyph_strokes(cell):
            for i in range(len(poly) - 1):
                segs.append((poly[i][0] + cx, poly[i][1] + cy, poly[i + 1][0] + cx, poly[i + 1][1] + cy))
        if not segs:
            continue
        x0 = int(cx - 48)
        x1 = int(cx + 48)
        y0 = int(cy - 84)
        y1 = int(cy + 84)
        for y in range(y0, y1):
            for x in range(x0, x1):
                px = x + 0.5
                py = y + 0.5
                best = 1e9
                for s in segs:
                    d = _seg_dist(px, py, s[0], s[1], s[2], s[3])
                    if d < best:
                        best = d
                ink[y * w + x] = _clamp(0.5 - (best - stroke_r))

    def sampler(u, v):
        x = min(w - 1, int(u * w))
        y = min(h - 1, int(v * h))
        k = ink[y * w + x]
        grain = _tnoise(u, v, 40.0, 20.0, 66.0)
        base = 0.042 + 0.007 * grain
        r = base + (0.89 - base) * k
        g = base + (0.85 - base) * k
        b = base * 1.08 + (0.73 - base * 1.08) * k
        rough = 0.46 + 0.04 * grain + 0.16 * k
        return r, g, b, rough, 0.0, 0.04 * grain + 0.9 * k

    return _make_material("FlapNumerals", w, h, sampler, 0.25, 1.0)


# ---------------------------------------------------------------------------
# Mesh helpers
# ---------------------------------------------------------------------------

def _rrect(w, h, r, n=CORNER_SEGS):
    """Rounded rectangle loop in the (a, b) plane, CCW, 4*(n+1) points."""
    hw = w * 0.5 - r
    hh = h * 0.5 - r
    centres = ((hw, hh), (-hw, hh), (-hw, -hh), (hw, -hh))
    pts = []
    for q, (cx, cy) in enumerate(centres):
        for i in range(n + 1):
            a = (q + i / n) * (math.pi * 0.5)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _circle(r, n, teeth_r=None):
    pts = []
    for i in range(n):
        a = TAU * i / n
        rr = r if teeth_r is None or i % 2 == 0 else teeth_r
        pts.append((rr * math.cos(a), rr * math.sin(a)))
    return pts


def _loft(bm, uvl, rings, band_mats, u_rep, v_scale, closed_profile=False,
          cap_start=None, cap_end=None, cap_uv=None):
    """Skin a list of equal-length 3D rings. u wraps around each ring, v follows the profile."""
    n = len(rings[0])
    verts = [[bm.verts.new(p) for p in ring] for ring in rings]
    # u per vertex index: arc-length fraction around the first ring
    ref = rings[0]
    lens = [0.0]
    for j in range(n):
        lens.append(lens[-1] + (ref[(j + 1) % n] - ref[j]).length)
    us = [lens[j] / lens[-1] * u_rep for j in range(n + 1)]
    # v per ring: cumulative average distance between rings
    vs = [0.0]
    count = len(rings) + (1 if closed_profile else 0)
    for k in range(1, count):
        a = rings[(k - 1) % len(rings)]
        b = rings[k % len(rings)]
        dsum = 0.0
        for j in range(n):
            dsum += (b[j] - a[j]).length
        vs.append(vs[-1] + dsum / n * v_scale)
    bands = len(rings) - 1 + (1 if closed_profile else 0)
    for k in range(bands):
        k2 = (k + 1) % len(rings)
        for j in range(n):
            j2 = (j + 1) % n
            f = bm.faces.new((verts[k][j], verts[k][j2], verts[k2][j2], verts[k2][j]))
            f.material_index = band_mats[k] if k < len(band_mats) else band_mats[-1]
            uvs = ((us[j], vs[k]), (us[j + 1], vs[k]), (us[j + 1], vs[k + 1]), (us[j], vs[k + 1]))
            for loop, uv in zip(f.loops, uvs):
                loop[uvl].uv = uv
    for cap, idx in ((cap_start, 0), (cap_end, len(rings) - 1)):
        if cap is None:
            continue
        f = bm.faces.new(verts[idx])
        f.material_index = cap
        for loop in f.loops:
            loop[uvl].uv = cap_uv(loop.vert.co)
    return verts


def _box_uv(bm, uvl, scale, faces=None):
    for f in (faces if faces is not None else bm.faces):
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uvl].uv = (co.x * scale, co.y * scale)
            elif ax >= ay:
                loop[uvl].uv = (co.y * scale, co.z * scale)
            else:
                loop[uvl].uv = (co.x * scale, co.z * scale)


def _sharpen(bm, angle_deg=34.0):
    lim = math.radians(angle_deg)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        if len(e.link_faces) == 2:
            if e.link_faces[0].normal.angle(e.link_faces[1].normal, 0.0) > lim:
                e.smooth = False
        else:
            e.smooth = False


def _finish(bm, name, mats, matrix=None, recalc=True):
    if matrix is not None:
        bmesh.ops.transform(bm, matrix=matrix, verts=bm.verts)
    if recalc:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _sharpen(bm)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    for m in mats:
        obj.data.materials.append(m)
    return obj


def _bevel_box(size, centre, bevel, segs=1):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = v.co.x * size[0] + centre[0]
        v.co.y = v.co.y * size[1] + centre[1]
        v.co.z = v.co.z * size[2] + centre[2]
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs,
                    affect="EDGES", clamp_overlap=True)
    bm.normal_update()
    return bm


def _cylinder(axis, r, a0, a1, centre, segs, cap_r=None):
    """Closed cylinder along axis 'X', 'Y' or 'Z' from a0 to a1 with optional domed end at a1."""
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.verify()
    circ = _circle(r, segs)

    def place(p, a):
        if axis == "X":
            return Vector((a, centre[1] + p[0], centre[2] + p[1]))
        if axis == "Y":
            return Vector((centre[0] + p[0], a, centre[2] + p[1]))
        return Vector((centre[0] + p[0], centre[1] + p[1], a))

    rings = [[place(p, a0) for p in circ], [place(p, a1) for p in circ]]
    if cap_r is not None:
        step = (a1 - a0) / abs(a1 - a0)
        rings.append([place((p[0] * cap_r, p[1] * cap_r), a1 + step * r * 0.35) for p in circ])
    _loft(bm, uvl, rings, [0], 1.0, 8.0, cap_start=0, cap_end=0,
          cap_uv=lambda co: (co.x * 20.0, co.y * 20.0 + co.z * 20.0))
    return bm


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------

def _clock_matrix(zc):
    return Matrix.Translation((0.0, 0.0, zc)) @ Matrix.Rotation(-TILT, 4, "X")


def _ring3(loop2d, y):
    return [Vector((a, y, b)) for a, b in loop2d]


def _build_sleeve(walnut, M):
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.verify()
    rings = []
    inner = _rrect(W - 2 * WALL, H - 2 * WALL, R - WALL)
    rings.append(_ring3(inner, D * 0.5))
    steps = 4
    for i in range(steps + 1):  # back fillet: back face -> side
        ph = (math.pi * 0.5) * i / steps
        ins = FIL - FIL * math.sin(ph)
        y = D * 0.5 - FIL + FIL * math.cos(ph)
        rings.append(_ring3(_rrect(W - 2 * ins, H - 2 * ins, R - ins), y))
    for i in range(steps + 1):  # front fillet: side -> front face
        ph = (math.pi * 0.5) * (steps - i) / steps
        ins = FIL - FIL * math.sin(ph)
        y = -D * 0.5 + FIL - FIL * math.cos(ph)
        rings.append(_ring3(_rrect(W - 2 * ins, H - 2 * ins, R - ins), y))
    rings.append(_ring3(inner, -D * 0.5))
    perim = 2.0 * (W + H)
    _loft(bm, uvl, rings, [0], round(perim / 0.45), 1.6, closed_profile=True)
    return _finish(bm, "WalnutSleeve", [walnut], M)


FASCIA_Y = -D * 0.5 + 0.008
WIN_W = 0.240
WIN_H = 0.098
WIN_R = 0.012
CHAMF = 0.003
RECESS_Y = FASCIA_Y + 0.030
FLAP_Y = FASCIA_Y + CHAMF + 0.010


def _build_fascia(alu, graphite, M):
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.verify()
    emb = 0.0015
    outer = _rrect(W - 2 * WALL + 2 * emb, H - 2 * WALL + 2 * emb, R - WALL + emb)
    win_top = _rrect(WIN_W + 2 * CHAMF, WIN_H + 2 * CHAMF, WIN_R + CHAMF)
    win = _rrect(WIN_W, WIN_H, WIN_R)
    exp = _rrect(WIN_W + 0.004, WIN_H + 0.004, WIN_R + 0.002)
    tp = 0.003
    rings = [
        _ring3(win, RECESS_Y),
        _ring3(win, FASCIA_Y + CHAMF),
        _ring3(win_top, FASCIA_Y),
        _ring3(outer, FASCIA_Y),
        _ring3(outer, FASCIA_Y + tp),
        _ring3(exp, FASCIA_Y + tp),
        _ring3(exp, RECESS_Y + 0.004),
    ]
    _loft(bm, uvl, rings, [1, 0, 0, 0, 0, 1], 1.0, 1.0, cap_start=1, cap_end=1,
          cap_uv=lambda co: (co.x * 3.0, co.z * 3.0))
    # brushed planar projection on the visible faces (streaks run horizontally)
    bm.normal_update()
    _box_uv(bm, uvl, 3.2)
    return _finish(bm, "AluminiumFascia", [alu, graphite], M)


def _build_rear(graphite, alu, M):
    objs = []
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.verify()
    emb = 0.0015
    outer = _rrect(W - 2 * WALL + 2 * emb, H - 2 * WALL + 2 * emb, R - WALL + emb)
    yb = D * 0.5 - 0.007
    _loft(bm, uvl, [_ring3(outer, yb), _ring3(outer, yb - 0.003)], [0], 1.0, 1.0,
          cap_start=0, cap_end=0, cap_uv=lambda co: (co.x * 3.0, co.z * 3.0))
    bm.normal_update()
    _box_uv(bm, uvl, 3.0)
    objs.append(_finish(bm, "RearServicePlate", [graphite], M))
    # battery hatch, proud of the plate
    bm = _bevel_box((0.090, 0.004, 0.040), (0.0, yb + 0.0005, -0.008), 0.0012, 2)
    _box_uv(bm, bm.loops.layers.uv.verify(), 3.0)
    objs.append(_finish(bm, "BatteryHatch", [graphite], M))
    # grip ridges on the hatch
    for i in range(4):
        bm = _bevel_box((0.003, 0.003, 0.022), (-0.012 + i * 0.008, yb + 0.00345, -0.008), 0.0009, 1)
        _box_uv(bm, bm.loops.layers.uv.verify(), 3.0)
        objs.append(_finish(bm, "HatchGrip" + str(i), [graphite], M))
    # four corner screws
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            bm = _cylinder("Y", 0.0036, yb - 0.0015, yb + 0.0012,
                           (sx * 0.112, 0.0, sz * 0.043), 12, cap_r=0.6)
            objs.append(_finish(bm, "RearScrew", [alu], M))
    return objs


def _flap_uv(bm, uvl, xc, glyph):
    for f in bm.faces:
        front = f.normal.y < -0.6
        for loop in f.loops:
            co = loop.vert.co
            if front:
                u = (glyph * CELL_W + CELL_W * 0.5 + (co.x - xc) * PX_PER_M) / ATLAS_W
                v = (ATLAS_H * 0.5 + co.z * PX_PER_M) / ATLAS_H
            else:
                u = (3.5 * CELL_W + (co.x - xc) * 200.0) / ATLAS_W
                v = 0.5 + (co.z + co.y) * 0.8
            loop[uvl].uv = (u, v)


def _build_flaps(flapmat, graphite, ivory, alu, M):
    objs = []
    for i in range(4):
        xc = DIGIT_X[i]
        for half in (1.0, -1.0):
            zc = half * (SPLIT + FLAP_H * 0.5)
            bm = _bevel_box((TILE_W, FLAP_T, FLAP_H), (xc, FLAP_Y, zc), 0.0008, 2)
            _flap_uv(bm, bm.loops.layers.uv.verify(), xc, DIGIT_GLYPH[i])
            objs.append(_finish(bm, "Flap" + str(i) + ("Upper" if half > 0 else "Lower"), [flapmat], M))
        # the next flap waiting in the stack, peeking behind the upper flap
        bm = _bevel_box((TILE_W - 0.002, FLAP_T * 0.8, 0.0388),
                        (xc, FLAP_Y + 0.00204, 0.00225 + 0.0388 * 0.5), 0.0006, 1)
        _flap_uv(bm, bm.loops.layers.uv.verify(), xc, 3)
        objs.append(_finish(bm, "FlapStack" + str(i), [flapmat], M))
    depth = RECESS_Y + 0.0015 - (FLAP_Y - 0.0035)
    ymid = (RECESS_Y + 0.0015 + FLAP_Y - 0.0035) * 0.5
    # module cheeks between paired digits and the central colon bar
    for xc, wdt, nm in ((-0.061, 0.0022, "CheekL"), (0.061, 0.0022, "CheekR"), (0.0, 0.012, "ColonBar")):
        bm = _bevel_box((wdt, depth, 0.088), (xc, ymid, 0.0), 0.0006, 1)
        _box_uv(bm, bm.loops.layers.uv.verify(), 3.0)
        objs.append(_finish(bm, nm, [graphite], M))
    # colon dots
    front = FLAP_Y - 0.0035
    for sz in (1.0, -1.0):
        bm = _cylinder("Y", 0.0030, front + 0.0015, front - 0.0012, (0.0, 0.0, sz * 0.014), 14, cap_r=0.55)
        objs.append(_finish(bm, "ColonDot", [ivory], M))
    # shared hinge axle, seated in both recess walls
    bm = _cylinder("X", 0.00112, -WIN_W * 0.5 - 0.0015, WIN_W * 0.5 + 0.0015, (0.0, FLAP_Y+.0007, 0.0), 10)
    objs.append(_finish(bm, "HingeAxle", [graphite], M))
    return objs


def _build_wheel(alu, M):
    objs = []
    n = 48
    xi = W * 0.5 + 0.003
    xo = xi + 0.010
    cy = 0.014
    rr = 0.024
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.verify()

    def ring(r, x, teeth=None):
        return [Vector((x, cy + p[0], p[1])) for p in _circle(r, n, teeth)]

    rings = [
        ring(0.0065, xi),
        ring(rr - 0.0025, xi),
        ring(rr - 0.0006, xi + 0.0011, rr - 0.0018),
        ring(rr, xi + 0.0022, rr - 0.0016),
        ring(rr, xo - 0.0022, rr - 0.0016),
        ring(rr - 0.0006, xo - 0.0011, rr - 0.0018),
        ring(rr - 0.0025, xo),
        ring(0.0165, xo),
        ring(0.0165, xo - 0.0007),
        ring(0.0150, xo - 0.0007),
        ring(0.0150, xo),
        ring(0.0080, xo),
        ring(0.0080, xo + 0.0016),
        ring(0.0062, xo + 0.0026),
    ]
    _loft(bm, uvl, rings, [0], 2.0, 30.0, cap_start=0, cap_end=0,
          cap_uv=lambda co: (co.y * 30.0, co.z * 30.0))
    objs.append(_finish(bm, "SettingWheel", [alu], M))
    bm = _cylinder("X", 0.0036, W * 0.5 - 0.006, xi + 0.0015, (0.0, cy, 0.0), 12)
    objs.append(_finish(bm, "WheelSpindle", [alu], M))
    return objs


def _fillet_path(pts, radius, segs):
    """2D (y, z) polyline with circular fillets at interior corners."""
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        p0 = Vector(pts[i - 1])
        p1 = Vector(pts[i])
        p2 = Vector(pts[i + 1])
        d0 = (p0 - p1).normalized()
        d1 = (p2 - p1).normalized()
        ang = d0.angle(d1)
        t = radius / math.tan(ang * 0.5)
        a = p1 + d0 * t
        b = p1 + d1 * t
        bis = (d0 + d1).normalized()
        c = p1 + bis * (radius / math.sin(ang * 0.5))
        va = a - c
        vb = b - c
        sweep = math.atan2(va.x * vb.y - va.y * vb.x, va.dot(vb))
        a0 = math.atan2(va.y, va.x)
        for s in range(segs + 1):
            th = a0 + sweep * s / segs
            out.append((c.x + radius * math.cos(th), c.y + radius * math.sin(th)))
    out.append(pts[-1])
    return out


def _build_stand(alu, rubber, M):
    objs = []
    ts = 0.005
    ws = 0.160
    lift = 0.003
    # seat under the housing (clock local), transformed to world
    seat_z = -H * 0.5 - ts * 0.5 + 0.0015
    s0 = M @ Vector((0.0, -0.046, seat_z))
    s1 = M @ Vector((0.0, 0.050, seat_z))
    foot_z = lift + ts * 0.5
    f1 = (s1.y + 0.024, foot_z)
    f0 = (-0.096, foot_z)
    path = _fillet_path([(s0.y, s0.z), (s1.y, s1.z), f1, f0], 0.013, 7)
    sect = _rrect(ws, ts, 0.0022, 3)
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.verify()
    rings = []
    for i, p in enumerate(path):
        pa = Vector(path[max(0, i - 1)])
        pb = Vector(path[min(len(path) - 1, i + 1)])
        tng = (pb - pa).normalized()
        nrm = Vector((-tng.y, tng.x))
        rings.append([Vector((a, p[0] + nrm.x * b, p[1] + nrm.y * b)) for a, b in sect])
    _loft(bm, uvl, rings, [0], 1.0, 4.0, cap_start=0, cap_end=0,
          cap_uv=lambda co: (co.x * 4.0, co.z * 4.0))
    objs.append(_finish(bm, "CantileverStand", [alu]))
    # rubber feet
    for fx in (-0.058, 0.058):
        for fy in (-0.082, f1[0] - 0.024):
            bm = _cylinder("Z", 0.0085, 0.0, lift + 0.0016, (fx, fy, 0.0), 16)
            objs.append(_finish(bm, "RubberFoot", [rubber]))
    return objs


def _ground_and_centre():
    bpy.context.view_layer.update()
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    zs = []
    ys = []
    for o in objs:
        for v in o.data.vertices:
            w = o.matrix_world @ v.co
            zs.append(w.z)
            ys.append(w.y)
    dz = -min(zs)
    dy = -0.5 * (min(ys) + max(ys))
    shift = Matrix.Translation((0.0, dy, dz))
    for o in objs:
        o.data.transform(shift)
    bpy.context.view_layer.update()


from math import pi, sin, cos, sqrt, floor, atan2, hypot
from mathutils import Vector as V, Matrix

X, Y, Z = V((1,0,0)), V((0,1,0)), V((0,0,1))
GEO = {}
GROUP = ''
SCALE = 1.0


def sat(a):
    return min(1.0, max(0.0, a))


def seed(i, j=0):
    n = (i*198491317 ^ j*6542989 ^ 0x85157af5) & 0xffffffff
    n = ((n ^ (n >> 16))*0x7feb352d) & 0xffffffff
    n = ((n ^ (n >> 15))*0x846ca68b) & 0xffffffff
    return ((n ^ (n >> 16)) & 65535)/65535


def cloud(u, v, nx, ny):
    # Seamless value noise, including the central differences on the map border.
    x, y = u*nx, v*ny
    ix, iy = floor(x), floor(y)
    a, b = x-ix, y-iy
    a, b = a*a*(3-2*a), b*b*(3-2*b)
    i, j, k, l = ix%nx, (ix+1)%nx, iy%ny, (iy+1)%ny
    return ((1-b)*((1-a)*seed(i,k)+a*seed(j,k)) +
            b*((1-a)*seed(i,l)+a*seed(j,l)))-.5


def finish(name, rgb, r, metal=0, kind='cast', sz=128, coat=0, strength=.32, paint=None):
    """Bake periodic diffuse, packed roughness/metal and tangent-space relief maps."""
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    shader = nt.nodes.get('Principled BSDF')
    if coat:
        shader.inputs['Coat Weight'].default_value = coat
        shader.inputs['Coat Roughness'].default_value = .18
    alb, orm, normals, levels = [], [], [], []
    for j in range(sz):
        v = (j+.5)/sz
        for i in range(sz):
            u = (i+.5)/sz
            n = seed(i,j)-.5
            a = cloud(u,v,5,5)
            b = cloud(u,v,21,21)
            c = cloud(u,v,63,63)
            if paint:
                color, rough, h = paint(u,v,a,b,c,n)
            else:
                if kind == 'wood':
                    # Quarter sawn grain with wandering medullary streaks and open pores.
                    w = v + .052*a + .01*sin(2*TAU*u) + .004*b
                    rings = sin(23*TAU*w + 2.1*sin(6*TAU*w))
                    pore = max(0, cloud(u,w,15,102)*3-.61)
                    t = .33*a+.12*b+.13*rings+.19*cloud(u,w,5,96)-.56*pore+.10*n
                    h = .05*rings+.035*n-.19*pore
                elif kind == 'turned':
                    t = .12*a+.06*b+.058*n+.046*sin(TAU*(v*58+.03*b))
                    h = .06*sin(TAU*(v*58+.03*b))+.042*n
                elif kind == 'ore':
                    # Interlocking mineral grain and pitted seams.
                    pit = max(0,-.44-c-.25*b-.17*n)
                    t = .4*a+.34*b+.28*c+.18*n-1.8*pit
                    h = .22*a+.24*b+.15*c+.14*n-.8*pit
                else:
                    t = .14*a+.11*b+.072*c+.06*n
                    h = .06*a+.03*b+.07*c+.047*n
                rough = r - t*.19 + .072*b + .037*n
                color = [channel*(1+t) for channel in rgb]
            alb.extend((sat(color[0]),sat(color[1]),sat(color[2]),1.))
            orm.extend((1.,sat(rough),metal,1.))
            levels.append(h)
    for j in range(sz):
        for i in range(sz):
            a = levels[j*sz+(i-1)%sz]-levels[j*sz+(i+1)%sz]
            b = levels[((j-1)%sz)*sz+i]-levels[((j+1)%sz)*sz+i]
            d = .5/sqrt(1+a*a+b*b)
            normals.extend((.5+a*d,.5+b*d,.5+d,1.))
    def sampler(tag, data, y):
        im = bpy.data.images.new(name.replace(' ','-')+'-'+tag,width=sz,height=sz,alpha=False)
        if tag != 'Color':
            im.colorspace_settings.name = 'Non-Color'
        im.pixels.foreach_set(data)
        node = nt.nodes.new('ShaderNodeTexImage')
        node.location = (-860,y)
        node.image = im
        return node.outputs['Color']
    link = nt.links.new
    link(sampler('Color',alb,420),shader.inputs['Base Color'])
    sep = nt.nodes.new('ShaderNodeSeparateColor')
    sep.location = (-515,0)
    link(sampler('Surface',orm,20),sep.inputs['Color'])
    link(sep.outputs['Green'],shader.inputs['Roughness'])
    link(sep.outputs['Blue'],shader.inputs['Metallic'])
    nm = nt.nodes.new('ShaderNodeNormalMap')
    nm.location = (-515,-340)
    nm.inputs['Strength'].default_value = strength
    link(sampler('Normal',normals,-400),nm.inputs['Color'])
    link(nm.outputs['Normal'],shader.inputs['Normal'])
    return mat


def group(label):
    global GROUP
    GROUP = label


def emit(m, vertices, faces, tex=None, smooth=False):
    # Keep cohesive components together while preserving UV corners and creases.
    pts, polys, charts, mats, soft = GEO.setdefault(GROUP, ([],[],[],[],[]))
    start = len(pts)
    p = [V(u) for u in vertices]
    pts.extend(tuple(v*SCALE) for v in p)
    for k,f in enumerate(faces):
        polys.append(tuple(start+i for i in f))
        mats.append(m)
        soft.append(smooth[k] if isinstance(smooth,list) else smooth)
        if tex is not None and tex[k] is not None:
            charts.extend(tex[k])
        else:
            n = (p[f[1]]-p[f[0]]).cross(p[f[2]]-p[f[0]])
            ax = max(range(3),key=lambda i:abs(n[i]))
            u,v = [(1,2),(0,2),(0,1)][ax]
            charts.extend((p[i][u]*2.5,p[i][v]*2.5) for i in f)


def assemble():
    for label,(pts,polys,charts,keys,soft) in GEO.items():
        mesh = bpy.data.meshes.new(label)
        mesh.from_pydata(pts,[],polys)
        ids = {}
        for k in keys:
            if k not in ids:
                ids[k] = len(ids)
                mesh.materials.append(k)
        layer = mesh.uv_layers.new(name='Grain')
        layer.data.foreach_set('uv',[a for pair in charts for a in pair])
        mesh.polygons.foreach_set('material_index',[ids[k] for k in keys])
        mesh.polygons.foreach_set('use_smooth',soft)
        mesh.update()
        obj = bpy.data.objects.new(label,mesh)
        bpy.context.scene.collection.objects.link(obj)


def basis(normal):
    w = V(normal).normalized()
    u = (Y if abs(w.y)<.9 else Z).cross(w).normalized()
    return u, w.cross(u), w


def loft(m, rows, end=True, smooth=True, repeats=None, vscale=2.5, closed=False, planar=None):
    """Skin rows of circular sections. Caps are planar and side UVs follow the surface."""
    n = len(rows[0])
    pts = [V(c) for ring in rows for c in ring]
    perimeter = [0]
    for j in range(n):
        perimeter.append(perimeter[-1]+(pts[j]-pts[(j+1)%n]).length)
    rep = max(1,round(perimeter[-1]*vscale)) if repeats is None else repeats
    u = [x*rep/perimeter[-1] for x in perimeter]
    faces, uv, shading = [],[],[]
    v = 0
    for k in range(len(rows)-1+int(closed)):
        a, b = k*n, ((k+1)%len(rows))*n
        h = v+(pts[b]-pts[a]).length*vscale
        for j in range(n):
            l = (j+1)%n
            f = (a+j,a+l,b+l,b+j)
            faces.append(f)
            uv.append([planar(pts[i]) for i in f] if planar else
                      [(u[j],v),(u[j+1],v),(u[j+1],h),(u[j],h)])
            shading.append(smooth[k] if isinstance(smooth,list) else smooth)
        v = h
    if end and not closed:
        for f in (tuple(reversed(range(n))),tuple(range(len(pts)-n,len(pts)))):
            faces.append(f)
            uv.append([planar(pts[i]) for i in f] if planar else None)
            shading.append(False)
    emit(m,pts,faces,uv,shading)


def turn(m, center, profile, n=32, axis=Z, closed=False, smooth=True, planar=None, phase=0):
    u,v,w = basis(axis)
    c = V(center)
    dirs = [u*cos(TAU*j/n+phase)+v*sin(TAU*j/n+phase) for j in range(n)]
    rows = [[c+h*w+r*d for d in dirs] for r,h in profile]
    loft(m,rows,closed=closed,smooth=smooth,planar=planar)


def axle(m, a, b, r, n=16, bevel=0):
    a, b = V(a), V(b)
    L = (b-a).length
    q = min(bevel,L*.33,r*.42)
    profile = [(r-q,0),(r,q),(r,L-q),(r-q,L)] if q else [(r,0),(r,L)]
    turn(m,a,profile,n,b-a,smooth=(n>8))


def drum(m, c, radius, length, n=32, axis=Z, bevel=0):
    off = V(axis).normalized()*(length*.5)
    axle(m,V(c)-off,V(c)+off,radius,n,bevel)


def box(m,c,size,ch=0,rot=None):
    a,b,h = (x*.5 for x in size)
    c = V(c)
    rows = []
    cut = min(ch,a*.48,b*.48,h*.48)
    for z,q in ([(-h,cut),(-h+cut,0),(h-cut,0),(h,cut)] if cut else [(-h,0),(h,0)]):
        xx,yy = a-q,b-q
        row=[]
        for sx,sy in ((1,1),(-1,1),(-1,-1),(1,-1)):
            if cut:
                r = cut - q*.7
                ends = ((xx,yy-r),(xx-r,yy))
                if sx*sy<0: ends = ends[::-1]
            else:
                ends = ((xx,yy),)
            for x,y in ends:
                pt = V((sx*x,sy*y,z))
                row.append(c+(rot@pt if rot else pt))
        rows.append(row)
    loft(m,rows,smooth=False)



def build():
    walnut = _make_material("OiledWalnut", 512, 512, _walnut_sampler, 0.30, 1.0,
                            coat=0.25, coat_rough=0.30)
    alu = _make_material("BrushedAluminium", 256, 256, _alu_sampler, 0.12, 1.0)
    graphite = _make_material("GraphitePowderCoat", 256, 256, _graphite_sampler, 0.20, 1.0)
    rubber = _make_material("BlackRubber", 64, 64, _rubber_sampler, 0.30, 1.0)
    ivory = _make_material("IvoryEnamel", 64, 64, _ivory_sampler, 0.15, 1.0)
    flaps = _flap_material()

    seat_rear_local = Vector((0.0, 0.050, -H * 0.5))
    probe = Matrix.Rotation(-TILT, 4, "X") @ seat_rear_local
    zc = 0.054 - probe.z
    M = _clock_matrix(zc)

    _build_sleeve(walnut, M)
    _build_fascia(alu, graphite, M)
    _build_rear(graphite, alu, M)
    _build_flaps(flaps, graphite, ivory, alu, M)
    _build_wheel(alu, M)
    _build_stand(alu, rubber, M)

    GEO.clear()
    group('Detail - brass bearings and flap retainers')
    copper=finish('Anodised amber',(.91,.46,.086),.281,metal=.773,kind='turned')
    for xc in DIGIT_X:
        for sign in (-1,1):
            p=V((xc+sign*.021,FLAP_Y,.0))
            drum(alu,p,.0031,.005,12,X)
            box(graphite,p-Y*.0032,(.003,.0028,.0088),.0007)
            box(alu,(p.x,FLAP_Y+.001,.041),(.0028,.013,.0022))
            box(alu,(p.x,FLAP_Y+.001,-.041),(.0028,.013,.0022))
        # A small orange index marks the active minute cassette.
        if xc==DIGIT_X[3]:
            box(copper,(xc,-.035,.047),(.018,.008,.004),.001)
    group('Detail - wheel witness marks')
    for i in range(12):
        a=TAU*i/12
        box(graphite if i else copper,(.163,.014+.0183*cos(a),.0183*sin(a)),(.0027,.004,.0019),0,Matrix.Rotation(a,3,'X'))
    drum(copper,(.1655,.014,0),.006,.002,16,X,.0006)
    group('Detail - rear grille, alarm slider and screws')
    for sign in (-1,1):
        for i in range(6):
            box(rubber,(sign*.083,.053,.003+.0075*i),(.044,.0031,.0035),.0007)
        for z in (-.043,.043):
            box(graphite,(sign*.112,.0542,z),(.004,.0015,.0009),0,Matrix.Rotation(.431,3,'Y'))
    box(rubber,(.01,.053,.033),(.044,.004,.012),.001)
    box(copper,(.023,.058,.033),(.015,.008,.01),.001)
    assemble()

    for obj in bpy.context.scene.objects:
        if obj.name.startswith('Detail -'):
            obj.data.transform(M)
    _ground_and_centre()
