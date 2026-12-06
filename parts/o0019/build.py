"""Deterministic Blender 5.3.0 builder for o0019: Pleated Paper Table Lantern."""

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
            dx = (h_grid[y][xp] - h_grid[y][xm]) * 1.1
            dy = (h_grid[yp][x] - h_grid[ym][x]) * 1.1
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


def _add_lathe(name, profile, segs, mat, smooth=True, pleat_amp=0.0):
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        if r <= 1e-5:
            rings.append([bm.verts.new((0.0, 0.0, z))])
        else:
            ring = []
            for s in range(segs):
                a = 2.0 * math.pi * s / segs
                rr = r + (pleat_amp if (pleat_amp > 0.0 and s % 2 == 0) else -pleat_amp if pleat_amp > 0.0 else 0.0)
                ring.append(bm.verts.new((rr * math.cos(a), rr * math.sin(a), z)))
            rings.append(ring)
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
    return _finish_mesh(bm, name, mat, smooth=smooth)


def _add_tube(name, points, radii, segs, mat):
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
        rings.append([bm.verts.new(p + (u * math.cos(2.0 * math.pi * s / segs) + v * math.sin(2.0 * math.pi * s / segs)) * rad) for s in range(segs)])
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


def _add_sphere(name, r, segs, rings_n, loc, mat=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings_n, radius=r)
    return _finish_mesh(bm, name, mat, loc=loc)


def _ground_scene():
    bpy.context.view_layer.update()
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    min_z = min((o.matrix_world @ Vector(c)).z for o in objs for c in o.bound_box)
    for o in objs:
        o.location.z -= min_z
    bpy.context.view_layer.update()


def build():
    paper = _pbr_textures(
        "RicePaperShade", (0.95, 0.92, 0.84), roughness=0.78, metallic=0.0,
        grain_scale=24.0, grain_amp=0.08, normal_strength=0.40, tex_sz=64,
        emissive=(0.95, 0.82, 0.56), emissive_strength=0.35,
    )
    oak = _pbr_textures(
        "WhiteOakTripod", (0.68, 0.52, 0.34), roughness=0.44, metallic=0.0,
        grain_scale=10.0, grain_amp=0.14, streak_x=4.5, streak_y=0.65,
        normal_strength=0.40, coat=0.18, coat_rough=0.22, tex_sz=64,
    )
    brass = _pbr_textures(
        "LanternBrassCollar", (0.85, 0.66, 0.24), roughness=0.22, metallic=0.93,
        grain_scale=16.0, grain_amp=0.06, normal_strength=0.35, coat=0.32, coat_rough=0.12, tex_sz=64,
    )
    bulb = _pbr_textures(
        "WarmFilamentBulb", (1.0, 0.92, 0.72), roughness=0.18, metallic=0.0,
        grain_scale=8.0, grain_amp=0.03, normal_strength=0.10, coat=0.45, coat_rough=0.08,
        tex_sz=64, emissive=(1.0, 0.88, 0.58), emissive_strength=1.4,
    )

    for i in range(3):
        ang = i * 2.0 * math.pi / 3.0 + math.pi / 6.0
        ca, sa = math.cos(ang), math.sin(ang)
        leg_pts = [
            (0.295 * ca, 0.295 * sa, 0.0),
            (0.185 * ca, 0.185 * sa, 0.230),
            (0.055 * ca, 0.055 * sa, 0.490),
        ]
        _add_tube(f"OakTripodLeg_{i}", leg_pts, [0.017, 0.022, 0.026], 20, oak)

    _add_lathe("BrassTripodHub", [
        (0.0, 0.445), (0.072, 0.445), (0.078, 0.485), (0.066, 0.530),
        (0.044, 0.548), (0.0, 0.548),
    ], 40, brass)

    _add_lathe("BrassSocketStem", [
        (0.0, 0.535), (0.032, 0.535), (0.032, 0.615), (0.052, 0.635),
        (0.052, 0.695), (0.038, 0.708), (0.0, 0.708),
    ], 36, brass)

    _add_sphere("LanternGlowBulb", 0.068, 24, 16, loc=(0.0, 0.0, 0.765), mat=bulb)

    for i in range(3):
        ang = i * 2.0 * math.pi / 3.0
        ca, sa = math.cos(ang), math.sin(ang)
        _add_tube(f"ShadeSpiderArm_{i}", [
            (0.040 * ca, 0.040 * sa, 0.665),
            (0.245 * ca, 0.245 * sa, 0.665),
        ], 0.008, 12, brass)

    _add_lathe("ShadeBottomBrassRing", [
        (0.238, 0.645), (0.262, 0.645), (0.262, 0.672), (0.238, 0.672), (0.238, 0.645),
    ], 48, brass)

    shade_profile = [
        (0.232, 0.658),
        (0.252, 0.660),
        (0.320, 0.720),
        (0.358, 0.800),
        (0.355, 0.900),
        (0.310, 1.000),
        (0.238, 1.090),
        (0.168, 1.155),
        (0.150, 1.155),
        (0.218, 1.088),
        (0.290, 0.998),
        (0.334, 0.900),
        (0.337, 0.800),
        (0.300, 0.722),
        (0.232, 0.658),
    ]
    _add_lathe("PleatedRicePaperShade", shade_profile, 64, paper, smooth=False, pleat_amp=0.028)

    _add_lathe("ShadeTopBrassRing", [
        (0.145, 1.148), (0.172, 1.148), (0.172, 1.174), (0.145, 1.174), (0.145, 1.148),
    ], 48, brass)

    _ground_scene()
