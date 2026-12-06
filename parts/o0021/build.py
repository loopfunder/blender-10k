"""Deterministic Blender 5.3.0 builder for o0021: Brass Chamber Candlestick."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=14.0,
                  grain_amp=0.08, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.40, coat=0.0, coat_rough=0.14, tex_sz=64,
                  emissive=None, emissive_strength=1.0):
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if coat > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = coat_rough
    if emissive is not None:
        bsdf.inputs["Emission Color"].default_value = (*emissive, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emissive_strength

    alb = bpy.data.images.new(f"{name}_albedo", width=tex_sz, height=tex_sz, alpha=False)
    orm = bpy.data.images.new(f"{name}_orm", width=tex_sz, height=tex_sz, alpha=False)
    orm.colorspace_settings.name = "Non-Color"
    nrm = bpy.data.images.new(f"{name}_normal", width=tex_sz, height=tex_sz, alpha=False)
    nrm.colorspace_settings.name = "Non-Color"

    seed_off = sum(ord(c) * (i + 1) for i, c in enumerate(name)) * 0.137
    h_grid = [[0.0] * tex_sz for _ in range(tex_sz)]
    alb_px = [0.0] * (tex_sz * tex_sz * 4)
    orm_px = [0.0] * (tex_sz * tex_sz * 4)
    nrm_px = [0.0] * (tex_sz * tex_sz * 4)

    for y in range(tex_sz):
        v = y / tex_sz
        for x in range(tex_sz):
            u = x / tex_sz
            p = Vector((u * grain_scale * streak_x + seed_off,
                        v * grain_scale * streak_y + seed_off * 0.7,
                        seed_off * 0.3))
            val = 0.65 * noise.fractal(p, 0.9, 2.1, 3) + 0.35 * noise.noise(p * 2.7)
            h_grid[y][x] = val
            idx = (y * tex_sz + x) * 4
            shade = 1.0 + val * grain_amp * 2.0
            alb_px[idx] = max(0.0, min(1.0, base_rgb[0] * shade))
            alb_px[idx + 1] = max(0.0, min(1.0, base_rgb[1] * shade))
            alb_px[idx + 2] = max(0.0, min(1.0, base_rgb[2] * shade))
            alb_px[idx + 3] = 1.0
            orm_px[idx] = 1.0
            orm_px[idx + 1] = max(0.04, min(0.98, roughness + val * 0.08))
            orm_px[idx + 2] = metallic
            orm_px[idx + 3] = 1.0

    for y in range(tex_sz):
        ym, yp = (y - 1) % tex_sz, (y + 1) % tex_sz
        for x in range(tex_sz):
            xm, xp = (x - 1) % tex_sz, (x + 1) % tex_sz
            dx = (h_grid[y][xp] - h_grid[y][xm]) * 1.15
            dy = (h_grid[yp][x] - h_grid[ym][x]) * 1.15
            nv = Vector((-dx, -dy, 1.0)).normalized()
            idx = (y * tex_sz + x) * 4
            nrm_px[idx], nrm_px[idx + 1], nrm_px[idx + 2], nrm_px[idx + 3] = 0.5 + 0.5 * nv.x, 0.5 + 0.5 * nv.y, 0.5 + 0.5 * nv.z, 1.0

    alb.pixels.foreach_set(alb_px)
    orm.pixels.foreach_set(orm_px)
    nrm.pixels.foreach_set(nrm_px)

    t_alb = nt.nodes.new("ShaderNodeTexImage"); t_alb.image = alb
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])
    t_orm = nt.nodes.new("ShaderNodeTexImage"); t_orm.image = orm
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    t_nrm = nt.nodes.new("ShaderNodeTexImage"); t_nrm.image = nrm
    nmap = nt.nodes.new("ShaderNodeNormalMap"); nmap.inputs["Strength"].default_value = normal_strength
    nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _finish_mesh(bm, name, mat, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), uv_scale=2.2, smooth=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        face.smooth = smooth
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (co.x * uv_scale, co.y * uv_scale)
            elif ax >= ay and ax >= az:
                loop[uv_layer].uv = (co.y * uv_scale, co.z * uv_scale)
            else:
                loop[uv_layer].uv = (co.x * uv_scale, co.z * uv_scale)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = rot
    obj.data.materials.append(mat)
    return obj


def _add_lathe(name, profile, segs, mat, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0)):
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        if r <= 1e-5:
            rings.append([bm.verts.new((0.0, 0.0, z))])
        else:
            rings.append([bm.verts.new((r * math.cos(2.0 * math.pi * s / segs), r * math.sin(2.0 * math.pi * s / segs), z)) for s in range(segs)])
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        if len(r0) == 1 and len(r1) > 1:
            for s in range(segs):
                bm.faces.new((r0[0], r1[(s + 1) % segs], r1[s]))
        elif len(r0) > 1 and len(r1) == 1:
            for s in range(segs):
                bm.faces.new((r0[s], r0[(s + 1) % segs], r1[0]))
        elif len(r0) > 1 and len(r1) > 1:
            for s in range(segs):
                sn = (s + 1) % segs
                bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
    return _finish_mesh(bm, name, mat, loc=loc, rot=rot)


def _add_tube(name, points, radii, segs, mat, sx=1.0, sy=1.0):
    bm = bmesh.new()
    pts = [Vector(p) for p in points]
    n = len(pts)
    rings = []
    for i, p in enumerate(pts):
        t = (pts[1] - pts[0]).normalized() if i == 0 else (pts[-1] - pts[-2]).normalized() if i == n - 1 else (pts[i + 1] - pts[i - 1]).normalized()
        up = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.92 else Vector((1.0, 0.0, 0.0))
        u = t.cross(up).normalized()
        v = t.cross(u).normalized()
        rad = radii[i] if isinstance(radii, (list, tuple)) else radii
        rings.append([bm.verts.new(p + (u * (math.cos(2.0 * math.pi * s / segs) * sx) + v * (math.sin(2.0 * math.pi * s / segs) * sy)) * rad) for s in range(segs)])
    for i in range(n - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
    c0, c1 = bm.verts.new(pts[0]), bm.verts.new(pts[-1])
    for s in range(segs):
        sn = (s + 1) % segs
        bm.faces.new((c0, rings[0][sn], rings[0][s]))
        bm.faces.new((c1, rings[-1][s], rings[-1][sn]))
    return _finish_mesh(bm, name, mat)


def _add_sphere(name, r, segs, rings_n, loc, scale=(1.0, 1.0, 1.0), mat=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings_n, radius=r)
    for v in bm.verts:
        v.co.x *= scale[0]
        v.co.y *= scale[1]
        v.co.z *= scale[2]
    return _finish_mesh(bm, name, mat, loc=loc)


def _ground_scene():
    bpy.context.view_layer.update()
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    min_z = min((o.matrix_world @ Vector(c)).z for o in objs for c in o.bound_box)
    for o in objs:
        o.location.z -= min_z
    bpy.context.view_layer.update()


def build():
    brass = _pbr_textures(
        "SpunChamberBrass", (0.86, 0.68, 0.24), roughness=0.20, metallic=0.94,
        grain_scale=16.0, grain_amp=0.06, streak_x=3.0, streak_y=0.6,
        normal_strength=0.35, coat=0.34, coat_rough=0.12, tex_sz=64,
    )
    beeswax = _pbr_textures(
        "BeeswaxPillar", (0.91, 0.80, 0.54), roughness=0.46, metallic=0.0,
        grain_scale=12.0, grain_amp=0.08, normal_strength=0.25, coat=0.24, coat_rough=0.20, tex_sz=64,
    )
    wick = _pbr_textures(
        "CharredCottonWick", (0.08, 0.07, 0.06), roughness=0.90, metallic=0.0,
        grain_scale=28.0, grain_amp=0.10, normal_strength=0.50, tex_sz=64,
    )
    flame = _pbr_textures(
        "CandleFlame", (1.0, 0.78, 0.28), roughness=0.18, metallic=0.0,
        grain_scale=8.0, grain_amp=0.04, normal_strength=0.10, tex_sz=64,
        emissive=(1.0, 0.72, 0.24), emissive_strength=2.0,
    )

    _add_lathe("BrassSaucerBase", [
        (0.0, 0.0), (0.205, 0.0), (0.255, 0.032), (0.295, 0.082),
        (0.308, 0.104), (0.296, 0.114), (0.278, 0.102), (0.245, 0.052),
        (0.175, 0.028), (0.0, 0.028),
    ], 60, brass)

    ring_pts = [
        (-0.292, 0.0, 0.098),
        (-0.355, 0.0, 0.120),
        (-0.398, 0.0, 0.162),
        (-0.388, 0.0, 0.215),
        (-0.338, 0.0, 0.236),
        (-0.285, 0.0, 0.205),
        (-0.275, 0.0, 0.150),
        (-0.290, 0.0, 0.105),
    ]
    _add_tube("FingerRingHandle", ring_pts, 0.015, 18, brass, sx=0.75, sy=1.25)

    _add_lathe("BalusterCandleCup", [
        (0.0, 0.022), (0.102, 0.022), (0.106, 0.052), (0.072, 0.095),
        (0.052, 0.165), (0.068, 0.220), (0.054, 0.270), (0.088, 0.305),
        (0.132, 0.332), (0.138, 0.348), (0.118, 0.356), (0.084, 0.332), (0.0, 0.315),
    ], 56, brass)

    _add_lathe("BeeswaxCandlePillar", [
        (0.0, 0.305), (0.074, 0.305), (0.072, 0.480), (0.068, 0.650),
        (0.064, 0.745), (0.055, 0.762), (0.032, 0.742), (0.0, 0.735),
    ], 48, beeswax)

    _add_tube("CandleWick", [
        (0.0, 0.0, 0.730), (0.004, 0.0, 0.768), (0.008, 0.0, 0.802),
    ], 0.006, 12, wick)

    _add_sphere("CandleFlameTeardrop", 0.018, 18, 12, loc=(0.008, 0.0, 0.840), scale=(1.0, 1.0, 2.2), mat=flame)

    _add_lathe("ConicalBrassSnuffer", [
        (0.0, 0.0), (0.058, 0.0), (0.064, 0.014), (0.044, 0.065),
        (0.022, 0.125), (0.008, 0.155), (0.0, 0.162),
    ], 40, brass, loc=(0.165, 0.115, 0.030), rot=(0.18, -0.22, 0.0))

    _add_tube("SnufferHandleStem", [
        (0.165, 0.115, 0.075),
        (0.215, 0.155, 0.095),
        (0.258, 0.185, 0.105),
    ], 0.009, 14, brass)

    _ground_scene()
