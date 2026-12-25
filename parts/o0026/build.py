"""Studio Condenser Microphone (o0026) - CC0-1.0

A side-address condenser hangs on two courses of elastic cord inside a steel
ring mount. The mount pivots on a clevis above a cast desktop pedestal with a
hold-to-mute button. Modelled in metres at real size, Z up, address side to -Y.
Rebuild with tools/build_part.py. No randomness: all grain is hashed.
"""

import bpy
from math import pi, sin, cos, sqrt, floor, hypot, radians
from mathutils import Vector, Matrix

TAU = 2 * pi
X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
MATS = {}
PARTS = {}
STATE = {"part": "", "frame": Matrix.Identity(4)}


# ---------------------------------------------------------------- textures

def clamp(a):
    return min(1.0, max(0.0, a))


def q8(a):
    # Snap to 8-bit steps so the baked maps are the same on every machine.
    return floor(clamp(a) * 255 + 0.5) / 255


def lattice(i, j, k):
    n = (i * 374761393 + j * 668265263 + k * 2147483647 + 26026) & 0xffffffff
    n = ((n ^ (n >> 13)) * 1274126177) & 0xffffffff
    return ((n ^ (n >> 16)) & 0xffff) / 65535 - 0.5


def noise(u, v, nx, ny, k=0):
    """Tiling value noise in -0.5..0.5."""
    x, y = u * nx, v * ny
    i, j = floor(x), floor(y)
    a, b = x - i, y - j
    a, b = a * a * (3 - 2 * a), b * b * (3 - 2 * b)
    i0, i1, j0, j1 = i % nx, (i + 1) % nx, j % ny, (j + 1) % ny
    lo = lattice(i0, j0, k) * (1 - a) + lattice(i1, j0, k) * a
    hi = lattice(i0, j1, k) * (1 - a) + lattice(i1, j1, k) * a
    return lo * (1 - b) + hi * b


def bake(name, size, relief, shade, coat=0.0):
    """shade(u, v) -> (rgb, roughness, metallic, height in texels)."""
    w, h = size
    mat = bpy.data.materials.new(name)
    MATS[name] = mat
    tree = mat.node_tree
    bsdf = tree.nodes.get("Principled BSDF")
    if coat:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.12
    col, orm, nrm, lev = [], [], [], []
    for j in range(h):
        for i in range(w):
            c, r, m, z = shade((i + 0.5) / w, (j + 0.5) / h)
            col.extend((q8(c[0]), q8(c[1]), q8(c[2]), 1.0))
            orm.extend((1.0, q8(r), q8(m), 1.0))
            lev.append(z)
    for j in range(h):
        for i in range(w):
            gx = (lev[j * w + (i - 1) % w] - lev[j * w + (i + 1) % w]) * relief
            gy = (lev[((j - 1) % h) * w + i] - lev[((j + 1) % h) * w + i]) * relief
            s = 0.5 / sqrt(1 + gx * gx + gy * gy)
            nrm.extend((q8(0.5 + gx * s), q8(0.5 + gy * s), q8(0.5 + s), 1.0))

    def tex(tag, data, linear):
        im = bpy.data.images.new(name.replace(" ", "_") + "_" + tag, width=w, height=h, alpha=False)
        if linear:
            im.colorspace_settings.name = "Non-Color"
        im.pixels.foreach_set(data)
        node = tree.nodes.new("ShaderNodeTexImage")
        node.image = im
        return node.outputs["Color"]

    link = tree.links.new
    link(tex("color", col, False), bsdf.inputs["Base Color"])
    split = tree.nodes.new("ShaderNodeSeparateColor")
    link(tex("orm", orm, True), split.inputs["Color"])
    link(split.outputs["Green"], bsdf.inputs["Roughness"])
    link(split.outputs["Blue"], bsdf.inputs["Metallic"])
    bump = tree.nodes.new("ShaderNodeNormalMap")
    link(tex("normal", nrm, True), bump.inputs["Color"])
    link(bump.outputs["Normal"], bsdf.inputs["Normal"])


def hammertone(u, v):
    # Pooled enamel: dimples with bright rims, the usual finish on cast bases.
    a, b = noise(u, v, 26, 26, 1), noise(u, v, 47, 47, 2)
    d = a + 0.55 * b
    rim = clamp(1 - abs(d) * 7)
    k = 1 + 0.30 * d + 0.20 * rim + 0.05 * noise(u, v, 128, 128, 3)
    return (0.245 * k, 0.375 * k, 0.365 * k), 0.40 - 0.10 * rim + 0.12 * d, 0.35, 1.9 * d


def nickel(u, v):
    # Lathe lines run round the barrel; faint handling marks sit over them.
    fine = noise(u, v, 3, 128, 4)
    wide = noise(u, v, 2, 37, 5)
    haze = noise(u, v, 7, 5, 6)
    k = 1 + 0.10 * fine + 0.07 * wide + 0.05 * haze
    return (0.905 * k, 0.835 * k, 0.725 * k), 0.33 + 0.14 * haze + 0.10 * fine, 1.0, 0.30 * fine


def steel(u, v):
    fine = noise(u, v, 128, 4, 7)
    haze = noise(u, v, 6, 6, 8)
    k = 1 + 0.05 * fine + 0.06 * haze
    return (0.80 * k, 0.815 * k, 0.835 * k), 0.24 + 0.12 * haze + 0.05 * fine, 1.0, 0.14 * fine


def weave(u, v):
    # 16 x 16 plain-woven wires per tile, each passing over then under.
    x, y = u * 16, v * 16
    i, j = floor(x), floor(y)
    dx, dy = x - i - 0.5, y - j - 0.5
    sign = 1 if (i + j) % 2 == 0 else -1
    best, z = None, -3.0
    for off, along, s in ((dx, dy, sign), (dy, dx, -sign)):
        if abs(off) < 0.27:
            top = 2.4 * sqrt(1 - (off / 0.27) ** 2) + 1.5 * s * cos(pi * along)
            if top > z:
                z, best = top, s
    if best is None:
        return (0.018, 0.017, 0.017), 0.92, 0.0, -3.0
    k = 0.72 + 0.075 * z + 0.12 * noise(u, v, 16, 16, 9)
    return (0.90 * k, 0.76 * k, 0.56 * k), 0.36, 1.0, z


def elastic(u, v):
    # Braided cotton sleeve over rubber.
    a = sin(TAU * (3 * u + 6 * v))
    b = sin(TAU * (3 * u - 6 * v))
    h = max(a, b)
    fleck = 1.0 if (floor(3 * u + 6 * v) + floor(3 * u - 6 * v)) % 7 == 0 else 0.0
    k = 0.72 + 0.26 * h + 0.18 * noise(u, v, 64, 64, 10)
    c = (0.66 * k + 0.16 * fleck, 0.115 * k + 0.15 * fleck, 0.10 * k + 0.12 * fleck)
    return c, 0.78, 0.0, 1.1 * h


def rubber(u, v):
    a, b = noise(u, v, 90, 90, 11), noise(u, v, 17, 17, 12)
    k = 1 + 0.35 * a + 0.22 * b
    return (0.115 * k, 0.118 * k, 0.125 * k), 0.68 + 0.12 * a, 0.0, 0.6 * a


FONT = {"H": (17, 17, 17, 31, 17, 17, 17), "O": (14, 17, 17, 17, 17, 17, 14),
        "L": (16, 16, 16, 16, 16, 16, 31), "D": (30, 17, 17, 17, 17, 17, 30),
        "T": (31, 4, 4, 4, 4, 4, 4), "M": (17, 27, 21, 21, 17, 17, 17),
        "U": (17, 17, 17, 17, 17, 17, 14), "E": (31, 16, 16, 30, 16, 16, 31),
        " ": (0, 0, 0, 0, 0, 0, 0)}


def legend(u, v):
    """Atlas. Left half: cardioid badge. Right half: the pedestal plate."""
    ivory, ink, red = (0.90, 0.865, 0.77), (0.075, 0.09, 0.095), (0.70, 0.13, 0.10)
    grain = 0.035 * noise(u, v, 128, 128, 13)
    if u < 0.5:
        x, y = u * 4 - 1, v * 2 - 1
        r = hypot(x, y)
        c, z = ink, 0.0
        if 0.80 < r < 0.90:
            c, z = ivory, 1.0
        # Cardioid pickup pattern, lobe down toward the voice.
        px, py = x, -(y - 0.27)
        s = hypot(px, py)
        edge = 0.44 * (1 + (py / s if s > 1e-6 else 0))
        if abs(s - edge) < 0.062 and r < 0.75:
            c, z = ivory, 1.0
        if hypot(px, py) < 0.085:
            c, z = red, 1.0
    else:
        # Plate art spans 4 : 1 inside a square tile.
        x, y = (u - 0.5) * 2 * 100, v * 25
        c, z = ivory, 0.0
        if x < 1.6 or x > 98.4 or y < 1.6 or y > 23.4:
            c = ink
        word = "HOLD TO MUTE"
        gx, gy = floor(x - 14.5), floor((19.5 - y) / 2)
        if 0 <= gx < 6 * len(word) - 1 and 0 <= gy < 7 and gx % 6 < 5:
            if FONT[word[gx // 6]][gy] & (16 >> (gx % 6)):
                c, z = ink, -1.0
    return [a + grain for a in c], 0.42 + grain, 0.0, z


# ---------------------------------------------------------------- geometry

def part(name, frame=None):
    STATE["part"] = name
    STATE["frame"] = frame or Matrix.Identity(4)


def emit(mat, pts, faces, uvs):
    v, f, t, m = PARTS.setdefault(STATE["part"], ([], [], [], []))
    base = len(v)
    v.extend(STATE["frame"] @ Vector(p) for p in pts)
    for face, uv in zip(faces, uvs):
        f.append([base + i for i in face])
        t.extend(uv)
        m.append(mat)


def axes(direction):
    w = Vector(direction).normalized()
    u = (Z if abs(w.z) < 0.8 else X)
    u = (u - w * u.dot(w)).normalized()
    return u, w.cross(u), w


def skin(mat, rows, tile, caps=True, closed=False, planar=None, wrap=True):
    """Join matching cross-sections. tile = metres covered by one texture tile."""
    n = len(rows[0])
    pts = [Vector(p) for row in rows for p in row]
    widest = max(rows, key=lambda r: sum((r[j] - r[j - 1]).length for j in range(n)))
    arc = [0.0]
    for j in range(n):
        arc.append(arc[-1] + (widest[(j + 1) % n] - widest[j]).length)
    turns = max(1, floor(arc[-1] / tile + 0.5)) if wrap else arc[-1] / tile
    us = [a / arc[-1] * turns for a in arc]
    faces, uvs, v0 = [], [], 0.0
    for k in range(len(rows) if closed else len(rows) - 1):
        a, b = k * n, ((k + 1) % len(rows)) * n
        v1 = v0 + (pts[b] - pts[a]).length / tile
        for j in range(n):
            i = (j + 1) % n
            face = (a + j, a + i, b + i, b + j)
            faces.append(face)
            uvs.append([planar(pts[p]) for p in face] if planar and planar(pts[a], True) else
                       [(us[j], v0), (us[j + 1], v0), (us[j + 1], v1), (us[j], v1)])
        v0 = v1
    if caps and not closed:
        for start, flip in ((0, True), (len(pts) - n, False)):
            ring = list(range(start, start + n))
            if flip:
                ring.reverse()
            c = sum((pts[i] for i in ring), Vector()) / n
            nrm = Vector()
            for i in range(n):
                nrm += (pts[ring[i]] - c).cross(pts[ring[(i + 1) % n]] - c)
            u, w, _ = axes(nrm)
            faces.append(ring)
            uvs.append([planar(pts[i]) for i in ring] if planar and not flip else
                       [((pts[i] - c).dot(u) / tile, (pts[i] - c).dot(w) / tile) for i in ring])
    emit(mat, pts, faces, uvs)


def lathe(mat, at, axis, profile, n, tile, closed=False, planar=None, caps=True):
    u, v, w = axes(axis)
    at = Vector(at)
    spokes = [u * cos(TAU * j / n) + v * sin(TAU * j / n) for j in range(n)]
    skin(mat, [[at + w * h + s * r for s in spokes] for r, h in profile],
         tile, caps, closed, planar)


def rod(mat, a, b, r, n, tile, bevel=0.0, caps=True):
    a, b = Vector(a), Vector(b)
    length = (b - a).length
    prof = ([(r - bevel, 0), (r, bevel), (r, length - bevel), (r - bevel, length)]
            if bevel else [(r, 0), (r, length)])
    lathe(mat, a, b - a, prof, n, tile, caps=caps)


def torus(mat, at, axis, R, r, n, sides, tile):
    lathe(mat, at, axis, [(R + r * cos(TAU * i / sides), r * sin(TAU * i / sides))
                          for i in range(sides)], n, tile, True)


def link_plate(mat, a, b, r, normal, thick, bevel, tile, arc=5):
    """Round-ended plate from a to b, centred on their plane."""
    a, b = Vector(a), Vector(b)
    w = Vector(normal).normalized()
    d = (b - a).normalized()
    s = w.cross(d)

    def outline(rad, h):
        ring = []
        for c, start in ((b, -pi / 2), (a, pi / 2)):
            for i in range(arc + 1):
                t = start + pi * i / arc
                ring.append(c + d * (rad * cos(t)) + s * (rad * sin(t)) + w * h)
        return ring
    t = thick / 2
    skin(mat, [outline(r - bevel, -t), outline(r, bevel - t),
               outline(r, t - bevel), outline(r - bevel, t)], tile)


def block(mat, at, size, bevel, tile, face_uv=None):
    at = Vector(at)
    x, y, z = (s / 2 for s in size)

    def ring(k, h):
        c = bevel
        a, b = x - k, y - k
        return [at + Vector(p) for p in (
            (a, c - b, h), (a, b - c, h), (a - c, b, h), (c - a, b, h),
            (-a, b - c, h), (-a, c - b, h), (c - a, -b, h), (a - c, -b, h))]
    skin(mat, [ring(bevel * 0.7, -z), ring(0, bevel * 0.7 - z),
               ring(0, z - bevel * 0.7), ring(bevel * 0.7, z)], tile, planar=face_uv)


def tube(mat, path, r, sides, tile):
    path = [Vector(p) for p in path]
    rows, u = [], None
    for i, p in enumerate(path):
        d = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        u = (u - d * u.dot(d)).normalized() if u else axes(d)[0]
        v = d.cross(u)
        rows.append([p + (u * cos(TAU * j / sides) + v * sin(TAU * j / sides)) * r
                     for j in range(sides)])
    skin(mat, rows, tile)


def spline(points, steps):
    """Catmull-Rom through the points."""
    p = [Vector(q) for q in points]
    p = [p[0] * 2 - p[1]] + p + [p[-1] * 2 - p[-2]]
    out = []
    for i in range(1, len(p) - 2):
        a, b, c, d = p[i - 1:i + 3]
        for s in range(steps):
            t = s / steps
            out.append((b * 2 + (c - a) * t + (a * 2 - b * 5 + c * 4 - d) * t * t
                        + (b * 3 - a - c * 3 + d) * t ** 3) * 0.5)
    return out + [p[-2]]


def knurl(mat, at, axis, r, length, teeth, tile):
    """Grip with real flutes, so the outline stays toothed at the edge."""
    u, v, w = axes(axis)
    at = Vector(at)
    n = teeth * 2
    rows = []
    for h, k, deep in ((0, 0.86, 0), (length * 0.16, 1, 1), (length * 0.84, 1, 1), (length, 0.86, 0)):
        rows.append([at + w * h + (u * cos(TAU * j / n) + v * sin(TAU * j / n))
                     * (r * k * (1 - 0.17 * deep * (j % 2))) for j in range(n)])
    skin(mat, rows, tile)


def around(angle, r, z):
    return Vector((r * cos(angle), r * sin(angle), z))


# ---------------------------------------------------------------- the object

ENAMEL, NICKEL, STEEL = "Hammertone enamel", "Champagne nickel", "Satin steel"
MESH, CORD, RUBBER = "Woven grille wire", "Oxblood elastic", "Black rubber"
LEGEND, BUTTON = "Printed legends", "Mute button"

STEM_Y = 0.0525
PIVOT_Z = 0.2560


def pedestal():
    part("Pedestal casting")
    lathe(ENAMEL, (0, 0, 0), Z,
          [(0.0835, 0.0030), (0.0880, 0.0060), (0.0890, 0.0095), (0.0890, 0.0150),
           (0.0870, 0.0195), (0.0820, 0.0230), (0.0740, 0.0250), (0.0480, 0.0270)],
          44, 0.055, planar=lambda p, ask=False: (p.z > 0.0225) if ask else (p.x / 0.055, p.y / 0.055))
    # Foot ring, and the bolt that holds the ballast plate.
    lathe(RUBBER, (0, 0, 0), Z, [(0.0800, 0), (0.0815, 0.0050), (0.0560, 0.0050), (0.0575, 0)],
          24, 0.03, True)
    lathe(STEEL, (0, 0, 0.0008), Z, [(0.0085, 0), (0.0100, 0.0012), (0.0100, 0.0040)], 6, 0.02)
    lathe(STEEL, (0, 0, 0), Z, [(0.0875, 0.0108), (0.0905, 0.0108), (0.0905, 0.0134), (0.0875, 0.0134)],
          44, 0.02, caps=False)

    part("Hold-to-mute button")
    lathe(STEEL, (0, -0.020, 0.0240), Z,
          [(0.0145, 0), (0.0145, 0.0046), (0.0130, 0.0062), (0.0110, 0.0062), (0.0105, 0.0045)],
          18, 0.02, caps=False)
    lathe(BUTTON, (0, -0.020, 0.0270), Z,
          [(0.0092, 0), (0.0092, 0.0052), (0.0080, 0.0068), (0.0050, 0.0077), (0.0018, 0.0080)],
          16, 0.02)
    block(LEGEND, (0, -0.0535, 0.0268), (0.060, 0.015, 0.0036), 0.0012, 5.0,
          lambda p, ask=False: False if ask else
          (0.75 + p.x / 0.060 * 0.5, 0.5 + (p.y + 0.0535) / 0.015))
    for x in (-0.0265, 0.0265):
        lathe(STEEL, (x, -0.0535, 0.0252), Z, [(0.0024, 0), (0.0024, 0.0040), (0.0012, 0.0050)], 8, 0.01)


def column():
    part("Telescoping column")
    lathe(STEEL, (0, STEM_Y, 0.0230), Z,
          [(0.0200, 0), (0.0200, 0.0045), (0.0180, 0.0065), (0.0130, 0.0075), (0.0098, 0.0105)],
          20, 0.02, caps=False)
    for k in range(3):
        c = around(TAU * k / 3 + pi / 6, 0.0157, 0.0285) + Vector((0, STEM_Y, 0))
        rod(RUBBER, c, c + Z * 0.0022, 0.0020, 6, 0.01)
    rod(ENAMEL, (0, STEM_Y, 0.0250), (0, STEM_Y, 0.1420), 0.0098, 18, 0.055, caps=False)
    knurl(STEEL, (0, STEM_Y, 0.1390), Z, 0.0140, 0.0190, 12, 0.02)
    rod(NICKEL, (0, STEM_Y, 0.1560), (0, STEM_Y, 0.2330), 0.0070, 16, 0.03, caps=False)
    # Clevis: two cheeks on a turned seat.
    lathe(STEEL, (0, STEM_Y, 0.2260), Z,
          [(0.0085, 0), (0.0125, 0.0030), (0.0125, 0.0100), (0.0110, 0.0115)], 16, 0.02)
    for x in (-0.0084, 0.0084):
        link_plate(STEEL, (x, STEM_Y, 0.2390), (x, STEM_Y, PIVOT_Z), 0.0095, X, 0.0050, 0.0010, 0.02)
    rod(STEEL, (-0.0150, STEM_Y, PIVOT_Z), (0.0150, STEM_Y, PIVOT_Z), 0.0036, 10, 0.02)
    lathe(STEEL, (-0.0095, STEM_Y, PIVOT_Z), -X, [(0.0066, 0), (0.0066, 0.0045), (0.0052, 0.0058)], 6, 0.02)
    lathe(STEEL, (0.0095, STEM_Y, PIVOT_Z), X, [(0.0070, 0), (0.0070, 0.0040)], 12, 0.02, caps=False)
    knurl(RUBBER, (0.0125, STEM_Y, PIVOT_Z), X, 0.0135, 0.0120, 10, 0.03)
    lathe(STEEL, (0.0235, STEM_Y, PIVOT_Z), X, [(0.0062, 0), (0.0062, 0.0020), (0.0050, 0.0030)], 12, 0.02)


RING_R, RING_T = 0.0570, 0.0040
TOP_OUT, TOP_IN, LOW_IN, LOW_OUT = 0.0140, -0.0020, -0.0400, -0.0560


def shock_mount(frame):
    part("Shock mount rings", frame)
    for z in (TOP_OUT, LOW_OUT):
        torus(STEEL, (0, 0, z), Z, RING_R, RING_T, 32, 6, 0.025)
    for deg in (0, 180, 225, 315):
        a = around(radians(deg), RING_R, 0)
        rod(STEEL, a + Z * LOW_OUT, a + Z * TOP_OUT, 0.0027, 6, 0.02, caps=False)
    part("Yoke", frame)
    # Rear yoke and tongue carry the whole basket to the clevis.
    block(ENAMEL, (0, RING_R + 0.0030, (TOP_OUT + LOW_OUT) / 2), (0.0200, 0.0110, 0.0820), 0.0020, 0.055)
    link_plate(ENAMEL, (0, 0.0640, -0.0220), (0, 0.0780, -0.0220), 0.0090, X, 0.0100, 0.0010, 0.055)
    for z in (0.0010, -0.0430):
        lathe(STEEL, (0, RING_R + 0.0075, z), Y, [(0.0045, 0), (0.0045, 0.0030), (0.0032, 0.0042)], 10, 0.02)

    part("Inner cradle", frame)
    for z in (TOP_IN, LOW_IN):
        lathe(ENAMEL, (0, 0, z), Z,
              [(0.0264, -0.0040), (0.0320, -0.0032), (0.0320, 0.0032), (0.0264, 0.0040)], 32, 0.055, caps=False)
    for k in range(4):
        a = around(TAU * k / 4 + pi / 8, 0.0305, 0)
        rod(ENAMEL, a + Z * LOW_IN, a + Z * TOP_IN, 0.0026, 6, 0.055, caps=False)

    part("Elastic suspension", frame)
    for zi, zo in ((TOP_IN, TOP_OUT), (LOW_IN, LOW_OUT)):
        for k in range(8):
            a = TAU * k / 8
            peg = around(a, 0.0350, zi)
            rod(STEEL, around(a, 0.0308, zi), around(a, 0.0368, zi), 0.0025, 5, 0.01)
            b = a + TAU / 16
            hook = around(b, RING_R, zo)
            t = Vector((-sin(b), cos(b), 0))
            # The cord takes one turn round the ring between pegs.
            rod(CORD, hook - t * 0.0034, hook + t * 0.0034, RING_T + 0.0017, 7, 0.009)
            # Leave the ring on its inner side, not through its centre.
            seat = around(b, RING_R - RING_T, zo)
            for c, s in ((a, -1), (a + TAU / 8, 1)):
                end = around(c, 0.0350, zi)
                rod(CORD, seat + t * (s * 0.0014), end + (seat - end).normalized() * 0.0005,
                    0.0017, 5, 0.009, caps=False)


GRILLE_LOW, GRILLE_R = 0.0480, 0.0282


def microphone(frame):
    part("Microphone barrel", frame)
    lathe(NICKEL, (0, 0, 0), Z,
          [(0.0150, -0.0870), (0.0225, -0.0855), (0.0258, -0.0820), (0.0270, -0.0770),
           (0.0270, -0.0700), (0.0254, -0.0690), (0.0270, -0.0660),
           (0.0270, 0.0405), (0.0254, 0.0425), (0.0270, 0.0445), (0.0270, 0.0490)],
          32, 0.03)
    lathe(STEEL, (0, 0, -0.0850), -Z,
          [(0.0125, 0), (0.0125, 0.0040), (0.0100, 0.0052), (0.0100, 0.0290), (0.0090, 0.0302)], 18, 0.02)
    lathe(RUBBER, (0, 0, -0.1140), -Z,
          [(0.0082, 0), (0.0082, 0.0060), (0.0066, 0.0080), (0.0066, 0.0110), (0.0046, 0.0220)], 12, 0.03)
    block(STEEL, (0, 0.0098, -0.0970), (0.0070, 0.0040, 0.0100), 0.0010, 0.02)
    # Badge marks the live side.
    lathe(STEEL, (0, -0.0245, 0.0255), -Y,
          [(0.0100, 0), (0.0100, 0.0042), (0.0090, 0.0052), (0.0082, 0.0052)], 20, 0.02, caps=False)
    u, v, _ = axes(-Y)
    c = Vector((0, -0.0245, 0.0255))
    lathe(LEGEND, c, -Y, [(0.0086, 0), (0.0084, 0.0046)], 20, 5.0,
          planar=lambda p, ask=False: False if ask else
          (0.25 + p.x / 0.0168 * 0.5, 0.5 + (p.z - c.z) / 0.0168))

    part("Grille head", frame)
    lo, r = GRILLE_LOW, GRILLE_R
    dome = [(r, lo), (r, lo + 0.0560)]
    for deg in (22, 45, 68, 90):
        a = radians(deg)
        dome.append((r - 0.0150 + 0.0150 * cos(a), lo + 0.0560 + 0.0150 * sin(a)))
    dome += [(0.0070, lo + 0.0722)]
    pitch = TAU * r / 7
    lathe(MESH, (0, 0, 0), Z, dome, 32, pitch,
          planar=lambda p, ask=False: (p.z > lo + 0.0650) if ask else (p.x / pitch, p.y / pitch))
    for z, h in ((lo + 0.0010, 0.0060), (lo + 0.0535, 0.0040)):
        lathe(NICKEL, (0, 0, z), Z,
              [(r - 0.0010, -h / 2), (r + 0.0018, 0.0010 - h / 2), (r + 0.0018, h / 2 - 0.0010),
               (r - 0.0010, h / 2)], 32, 0.03, caps=False)
    # One strap over the crown ties both sides of the basket together.
    out, inn = [], []
    line = [(r, lo + 0.0020), (r, lo + 0.0560)] + dome[2:6]
    line = line + [(0.0, lo + 0.0723)] + [(-a, b) for a, b in reversed(line)]
    rows = []
    for i, (a, b) in enumerate(line):
        p, q = line[max(i - 1, 0)], line[min(i + 1, len(line) - 1)]
        d = Vector((q[0] - p[0], 0, q[1] - p[1])).normalized()
        side = Vector((d.z, 0, -d.x))
        c = Vector((a, 0, b))
        rows.append([c + side * s + Y * w for s, w in
                     ((-0.0018, -0.0030), (-0.0018, 0.0030), (0.0008, 0.0030), (0.0016, 0.0022),
                      (0.0016, -0.0022), (0.0008, -0.0030))])
    skin(NICKEL, rows, 0.03)
    lathe(NICKEL, (0, 0, lo + 0.0715), Z, [(0.0062, 0), (0.0062, 0.0028), (0.0050, 0.0040)], 16, 0.03)
    lathe(RUBBER, (0, 0, lo + 0.0745), Z, [(0.0024, 0), (0.0024, 0.0020)], 6, 0.03)


def cable(frame):
    part("Signal cable")
    start = frame @ Vector((0, 0, -0.1330))
    down = (frame.to_3x3() @ -Z).normalized()
    # Slack loop, round the clip on the column, then down into the pedestal gland.
    pts = [start, start + down * 0.0120, (0.0030, -0.0010, 0.0800), (0.0110, 0.0170, 0.0690),
           (0.0155, 0.0400, 0.0760), (0.0225, 0.0560, 0.0730), (0.0290, 0.0600, 0.0520),
           (0.0300, 0.0580, 0.0260)]
    tube(RUBBER, spline(pts, 3), 0.0032, 6, 0.03)
    lathe(STEEL, (0.0300, 0.0580, 0.0230), Z,
          [(0.0078, 0), (0.0078, 0.0045), (0.0056, 0.0070), (0.0056, 0.0110), (0.0046, 0.0125)], 12, 0.02)
    block(RUBBER, (0.0125, 0.0480, 0.0757), (0.0120, 0.0130, 0.0070), 0.0015, 0.03)


# Round stock with few sides still has to shade as round.
SOFT = {"Shock mount rings": 65, "Elastic suspension": 76, "Inner cradle": 62, "Signal cable": 62}


def finish():
    for name, (pts, faces, uvs, mats) in PARTS.items():
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(pts, [], faces)
        slots = {}
        for m in mats:
            if m not in slots:
                slots[m] = len(slots)
                mesh.materials.append(MATS[m])
        mesh.polygons.foreach_set("material_index", [slots[m] for m in mats])
        mesh.polygons.foreach_set("use_smooth", [True] * len(faces))
        layer = mesh.uv_layers.new(name="UVMap")
        layer.data.foreach_set("uv", [c for uv in uvs for c in uv])
        mesh.set_sharp_from_angle(angle=radians(SOFT.get(name, 37)))
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)


def build():
    MATS.clear()
    PARTS.clear()
    bake(ENAMEL, (256, 256), 0.55, hammertone)
    bake(NICKEL, (256, 256), 0.8, nickel)
    bake(STEEL, (128, 128), 0.8, steel)
    bake(MESH, (256, 256), 0.55, weave)
    bake(CORD, (128, 128), 0.5, elastic)
    bake(RUBBER, (192, 192), 0.8, rubber)
    bake(LEGEND, (1024, 512), 0.5, legend)
    red = bpy.data.materials.new(BUTTON)
    MATS[BUTTON] = red
    shader = red.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (0.48, 0.022, 0.014, 1)
    shader.inputs["Roughness"].default_value = 0.34
    shader.inputs["Coat Weight"].default_value = 0.7
    shader.inputs["Coat Roughness"].default_value = 0.1

    # Lean the head nine degrees toward the voice, about the clevis bolt.
    tilt = Matrix.Rotation(radians(9), 4, "X")
    pivot = Vector((0, STEM_Y, PIVOT_Z))
    frame = Matrix.Translation(pivot) @ tilt @ Matrix.Translation(-Vector((0, 0.0780, -0.0220)))
    pedestal()
    column()
    shock_mount(frame)
    microphone(frame)
    cable(frame)
    finish()
