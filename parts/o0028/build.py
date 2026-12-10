"""Kestrel Workshop builder for o0028: Analog Pocket Compass (CC0-1.0).

A hinged brushed-brass pocket compass shown at museum display scale (about
0.5 m across): rounded case, graduated bezel ring with enamel-inlaid ticks,
dark enamel dial with brass markers, a jewel-capped pivot carrying a
suspended diamond needle (red north half, blued steel south half), glass
crystal, three-knuckle hinge with the lid standing open behind the case and
a sighting slot and wire, and a thumb sighting loop on the front lug.
Textures are generated procedurally in code with mathutils.noise.
"""

import math
import bmesh
import bpy
from mathutils import Matrix, Vector, noise

TEX = 64


def make_material(name, rgb, rough, metal, grain=10.0, amp=0.08, streak=(1.0, 1.0), nstr=0.5, alpha=1.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    alb = bpy.data.images.new(name + "_albedo", width=TEX, height=TEX, alpha=False)
    orm = bpy.data.images.new(name + "_orm", width=TEX, height=TEX, alpha=False)
    orm.colorspace_settings.name = "Non-Color"
    nrm = bpy.data.images.new(name + "_normal", width=TEX, height=TEX, alpha=False)
    nrm.colorspace_settings.name = "Non-Color"
    seed = sum(ord(c) * (i + 3) for i, c in enumerate(name)) * 0.0731
    h = [[0.0] * TEX for _ in range(TEX)]
    a_px = [0.0] * (TEX * TEX * 4)
    o_px = [0.0] * (TEX * TEX * 4)
    n_px = [0.0] * (TEX * TEX * 4)
    for y in range(TEX):
        for x in range(TEX):
            u = x / TEX
            v = y / TEX
            p = Vector((math.cos(u * 2 * math.pi) * grain * streak[0] * 0.3 + seed,
                        math.sin(u * 2 * math.pi) * grain * streak[0] * 0.3,
                        v * grain * streak[1] + seed * 0.5))
            val = 0.7 * noise.fractal(p, 0.8, 2.0, 4) + 0.3 * noise.noise(p * 3.1)
            h[y][x] = val
            grime = max(0.0, -val) * 0.35
            shade = 1.0 + val * amp * 2.0 - grime
            i = (y * TEX + x) * 4
            for c in range(3):
                a_px[i + c] = max(0.0, min(1.0, rgb[c] * shade))
            a_px[i + 3] = 1.0
            o_px[i] = 1.0
            o_px[i + 1] = max(0.04, min(0.98, rough + val * 0.10 + grime * 0.3))
            o_px[i + 2] = metal
            o_px[i + 3] = 1.0
    for y in range(TEX):
        for x in range(TEX):
            dx = (h[y][(x + 1) % TEX] - h[y][(x - 1) % TEX]) * 1.6
            dy = (h[(y + 1) % TEX][x] - h[(y - 1) % TEX][x]) * 1.6
            nv = Vector((-dx, -dy, 1.0)).normalized()
            i = (y * TEX + x) * 4
            n_px[i] = 0.5 + 0.5 * nv.x
            n_px[i + 1] = 0.5 + 0.5 * nv.y
            n_px[i + 2] = 0.5 + 0.5 * nv.z
            n_px[i + 3] = 1.0
    alb.pixels.foreach_set(a_px)
    orm.pixels.foreach_set(o_px)
    nrm.pixels.foreach_set(n_px)
    ta = nt.nodes.new("ShaderNodeTexImage")
    ta.image = alb
    nt.links.new(ta.outputs["Color"], bsdf.inputs["Base Color"])
    to = nt.nodes.new("ShaderNodeTexImage")
    to.image = orm
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(to.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = nrm
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = nstr
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = "BLEND"
    return mat


def finish(bm, name, mat, matrix=None, smooth=True, uv=4.0):
    if matrix is not None:
        bmesh.ops.transform(bm, matrix=matrix, verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uvl = bm.loops.layers.uv.verify()
    for f in bm.faces:
        f.smooth = smooth
        n = f.normal
        for lp in f.loops:
            co = lp.vert.co
            if abs(n.z) >= abs(n.x) and abs(n.z) >= abs(n.y):
                lp[uvl].uv = (co.x * uv, co.y * uv)
            elif abs(n.x) >= abs(n.y):
                lp[uvl].uv = (co.y * uv, co.z * uv)
            else:
                lp[uvl].uv = (co.x * uv, co.z * uv)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat)
    return ob


def lathe(name, prof, mat, segs=48, matrix=None, smooth=True):
    bm = bmesh.new()
    rings = []
    for r, z in prof:
        rings.append([bm.verts.new((r * math.cos(2 * math.pi * k / segs), r * math.sin(2 * math.pi * k / segs), z)) for k in range(segs)])
    for a, b in zip(rings[:-1], rings[1:]):
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((a[k], a[kn], b[kn], b[k]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    return finish(bm, name, mat, matrix, smooth)


def block(name, center, size, mat, rot=0.0, bevel=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
    return finish(bm, name, mat, Matrix.Translation(Vector(center)) @ Matrix.Rotation(rot, 4, "Z"), smooth=False)


def cyl(name, p0, p1, r, mat, segs=16):
    p0 = Vector(p0)
    d = Vector(p1) - p0
    q = Vector((0.0, 0.0, 1.0)).rotation_difference(d.normalized())
    m = Matrix.Translation(p0) @ q.to_matrix().to_4x4()
    return lathe(name, [(0.0, 0.0), (r, 0.0), (r, d.length), (0.0, d.length)], mat, segs, m)


def ring(name, center, big, small, mat, rot, segs=40, sides=12):
    bm = bmesh.new()
    rs = []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        rs.append([bm.verts.new(((big + small * math.cos(2 * math.pi * j / sides)) * math.cos(a),
                                 (big + small * math.cos(2 * math.pi * j / sides)) * math.sin(a),
                                 small * math.sin(2 * math.pi * j / sides))) for j in range(sides)])
    for i in range(segs):
        A = rs[i]
        B = rs[(i + 1) % segs]
        for j in range(sides):
            jn = (j + 1) % sides
            bm.faces.new((A[j], B[j], B[jn], A[jn]))
    return finish(bm, name, mat, Matrix.Translation(Vector(center)) @ rot)


def needle_half(name, tip, mat, matrix):
    bm = bmesh.new()
    t = bm.verts.new((tip, 0.0, 0.0))
    s1 = bm.verts.new((0.0, 0.02, 0.0))
    s2 = bm.verts.new((0.0, -0.02, 0.0))
    up = bm.verts.new((0.0, 0.0, 0.007))
    dn = bm.verts.new((0.0, 0.0, -0.004))
    bm.faces.new((t, s1, up))
    bm.faces.new((t, up, s2))
    bm.faces.new((t, dn, s1))
    bm.faces.new((t, s2, dn))
    bm.faces.new((s1, dn, s2, up))
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=2, use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    return finish(bm, name, mat, matrix, smooth=False)


def build():
    brass = make_material("brushed_brass", (0.66, 0.49, 0.24), 0.34, 1.0, grain=40.0, amp=0.025, streak=(1.0, 0.15), nstr=0.12)
    enamel = make_material("dark_dial_enamel", (0.05, 0.06, 0.065), 0.38, 0.0, grain=6.0, amp=0.05)
    red = make_material("north_red_enamel", (0.55, 0.09, 0.05), 0.35, 0.0, grain=8.0, amp=0.06)
    steel = make_material("blued_steel", (0.28, 0.31, 0.36), 0.24, 1.0, grain=18.0, amp=0.05, streak=(2.0, 0.5))
    glass = make_material("crystal_glass", (0.30, 0.34, 0.35), 0.03, 0.0, grain=3.0, amp=0.01, nstr=0.02, alpha=0.08)

    # rounded case shell, closed floor at the dial seat
    lathe("case", [(0.0, 0.0), (0.205, 0.0), (0.228, 0.005), (0.240, 0.018), (0.244, 0.040), (0.240, 0.062),
                   (0.232, 0.070), (0.212, 0.070), (0.206, 0.064), (0.206, 0.050), (0.0, 0.050)], brass)
    # graduated bezel ring (closed loop profile)
    lathe("bezel_ring", [(0.205, 0.066), (0.236, 0.066), (0.249, 0.071), (0.252, 0.078), (0.245, 0.086),
                         (0.226, 0.088), (0.205, 0.086), (0.205, 0.066)], brass, segs=64)
    for k in range(72):
        a = 2 * math.pi * k / 72
        long_tick = (k % 6 == 0)
        L = 0.016 if long_tick else 0.009
        r0 = 0.239 - L / 2
        block("bezel_tick_%d" % k, (r0 * math.cos(a), r0 * math.sin(a), 0.0875), (L, 0.0022 if not long_tick else 0.0034, 0.0035), enamel, rot=a)
    # dial plate and brass markers
    lathe("dial", [(0.0, 0.049), (0.2065, 0.049), (0.2065, 0.054), (0.0, 0.054)], enamel, segs=48)
    for k in range(36):
        a = 2 * math.pi * k / 36
        L = 0.03 if k % 9 == 0 else 0.014
        r0 = 0.195 - L / 2
        block("dial_marker_%d" % k, (r0 * math.cos(a), r0 * math.sin(a), 0.0545), (L, 0.004, 0.002), brass, rot=a)
    for k in range(4):
        a = math.pi / 2 * k
        bm = bmesh.new()
        p = [bm.verts.new((0.13, -0.012, 0.0)), bm.verts.new((0.17, 0.0, 0.0)), bm.verts.new((0.13, 0.012, 0.0)),
             bm.verts.new((0.13, -0.012, 0.003)), bm.verts.new((0.17, 0.0, 0.003)), bm.verts.new((0.13, 0.012, 0.003))]
        bm.faces.new((p[0], p[1], p[2]))
        bm.faces.new((p[5], p[4], p[3]))
        bm.faces.new((p[0], p[3], p[4], p[1]))
        bm.faces.new((p[1], p[4], p[5], p[2]))
        bm.faces.new((p[2], p[5], p[3], p[0]))
        finish(bm, "cardinal_pointer_%d" % k, red if k == 1 else brass, Matrix.Translation((0.0, 0.0, 0.053)) @ Matrix.Rotation(a, 4, "Z"), smooth=False)
    # pivot, jewel cap and the suspended diamond needle
    cyl("pivot_pin", (0.0, 0.0, 0.052), (0.0, 0.0, 0.0745), 0.005, steel, 12)
    nm = Matrix.Translation((0.0, 0.0, 0.070)) @ Matrix.Rotation(math.radians(74.0), 4, "Z")
    needle_half("needle_north", 0.165, red, nm)
    needle_half("needle_south", -0.165, steel, nm)
    lathe("jewel_cap", [(0.0, 0.0700), (0.011, 0.0715), (0.010, 0.0760), (0.005, 0.0790), (0.0, 0.0795)], brass, segs=20)
    # crystal
    lathe("crystal", [(0.0, 0.0805), (0.2075, 0.0805), (0.2075, 0.0835), (0.0, 0.0855)], glass, segs=48)
    # three-knuckle hinge at the back (+Y)
    hy, hz = 0.256, 0.090
    block("hinge_leaf_case", (0.0, 0.243, 0.076), (0.10, 0.026, 0.030), brass, bevel=0.003)
    for i, x0 in enumerate((-0.05, -0.016, 0.018)):
        cyl("hinge_knuckle_%d" % i, (x0, hy, hz), (x0 + 0.032, hy, hz), 0.012, brass, 20)
    cyl("hinge_pin", (-0.054, hy, hz), (0.054, hy, hz), 0.005, steel, 12)
    # lid, standing open behind the case (rotated about the hinge axis)
    pivot = Vector((0.0, hy, hz))
    open_m = Matrix.Translation(pivot) @ Matrix.Rotation(math.radians(-104.0), 4, "X") @ Matrix.Translation(-pivot)
    lathe("lid_shell", [(0.0, 0.100), (0.232, 0.100), (0.250, 0.093), (0.252, 0.084), (0.243, 0.084),
                        (0.228, 0.092), (0.0, 0.092)], brass, segs=56, matrix=open_m)
    block("lid_hinge_leaf", (0.0, 0.244, 0.093), (0.10, 0.03, 0.012), brass, bevel=0.002).data.transform(open_m)
    # sighting slot frame and wire in the lid
    sight = open_m @ Matrix.Translation((0.0, -0.05, 0.091))
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector((0.03, 0.30, 0.004)), verts=bm.verts)
    finish(bm, "lid_sight_bar", enamel, sight, smooth=False)
    cyl("sight_wire", open_m @ Vector((0.0, -0.20, 0.089)), open_m @ Vector((0.0, 0.10, 0.089)), 0.0025, steel, 8)
    # front lug and thumb sighting loop
    block("front_lug", (0.0, -0.250, 0.038), (0.06, 0.04, 0.026), brass, bevel=0.004)
    ring("thumb_loop", (0.0, -0.300, 0.038), 0.040, 0.0085, brass, Matrix.Rotation(math.radians(12.0), 4, "X"))
