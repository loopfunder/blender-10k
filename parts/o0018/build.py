"""Deterministic Blender 5.3.0 builder for o0018: Stand Mixer with Steel Bowl."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=14.0,
                  grain_amp=0.08, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.40, coat=0.0, coat_rough=0.14, tex_sz=64):
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if coat > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = coat_rough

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


def _finish_mesh(bm, name, mat, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), uv_scale=2.0, smooth=True):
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
    enamel = _pbr_textures(
        "EnamelCrimson", (0.68, 0.10, 0.11), roughness=0.18, metallic=0.04,
        grain_scale=12.0, grain_amp=0.05, normal_strength=0.22, coat=0.85, coat_rough=0.06, tex_sz=64,
    )
    steel = _pbr_textures(
        "BrushedMixingBowl", (0.78, 0.80, 0.82), roughness=0.22, metallic=0.95,
        grain_scale=18.0, grain_amp=0.06, streak_x=3.0, streak_y=0.6, normal_strength=0.35, coat=0.25, coat_rough=0.12, tex_sz=64,
    )
    chrome = _pbr_textures(
        "PolishedChrome", (0.86, 0.88, 0.90), roughness=0.10, metallic=0.98,
        grain_scale=16.0, grain_amp=0.03, normal_strength=0.18, coat=0.35, coat_rough=0.06, tex_sz=64,
    )
    rubber = _pbr_textures(
        "MatteRubberFoot", (0.08, 0.08, 0.09), roughness=0.86, metallic=0.0,
        grain_scale=24.0, grain_amp=0.08, normal_strength=0.45, tex_sz=64,
    )

    bx = 0.16
    for idx, (fx, fy) in enumerate([(-0.32, -0.20), (-0.32, 0.20), (0.28, -0.22), (0.28, 0.22)]):
        _add_lathe(f"RubberFoot_{idx}", [
            (0.0, 0.0), (0.048, 0.0), (0.052, 0.025), (0.046, 0.048), (0.0, 0.048),
        ], 28, rubber, loc=(fx, fy, 0.0))

    base_pts = [
        (-0.38, 0.0, 0.088),
        (-0.24, 0.0, 0.088),
        (-0.04, 0.0, 0.084),
        (0.16, 0.0, 0.082),
        (0.36, 0.0, 0.082),
    ]
    base_rads = [0.22, 0.26, 0.27, 0.28, 0.24]
    _add_tube("MixerBasePlinth", base_pts, base_rads, 36, enamel, sx=1.0, sy=0.26)

    _add_lathe("BowlLockingPlate", [
        (0.0, 0.125), (0.195, 0.125), (0.202, 0.145), (0.188, 0.165), (0.0, 0.165),
    ], 48, steel, loc=(bx, 0.0, 0.0))

    pedestal_pts = [
        (-0.28, 0.0, 0.11),
        (-0.30, 0.0, 0.26),
        (-0.28, 0.0, 0.44),
        (-0.23, 0.0, 0.62),
        (-0.18, 0.0, 0.78),
    ]
    pedestal_rads = [0.165, 0.148, 0.135, 0.132, 0.138]
    _add_tube("MixerPedestalNeck", pedestal_pts, pedestal_rads, 36, enamel, sx=1.15, sy=0.95)

    head_pts = [
        (-0.36, 0.0, 0.80),
        (-0.24, 0.0, 0.82),
        (-0.06, 0.0, 0.83),
        (0.14, 0.0, 0.82),
        (0.28, 0.0, 0.80),
        (0.36, 0.0, 0.78),
    ]
    head_rads = [0.135, 0.168, 0.175, 0.172, 0.145, 0.095]
    _add_tube("TiltingMotorHead", head_pts, head_rads, 40, enamel, sx=1.0, sy=1.02)

    _add_tube("ChromeTrimBand", [
        (-0.38, 0.0, 0.81),
        (-0.12, 0.0, 0.82),
        (0.18, 0.0, 0.81),
        (0.33, 0.0, 0.79),
    ], [0.142, 0.182, 0.176, 0.135], 36, chrome, sx=1.02, sy=0.18)

    _add_lathe("AttachmentHubBoss", [
        (0.0, -0.02), (0.072, -0.02), (0.075, 0.03), (0.068, 0.055), (0.0, 0.055),
    ], 32, chrome, loc=(0.355, 0.0, 0.785), rot=(0.0, math.pi * 0.5, 0.0))

    _add_tube("SpeedLever", [
        (-0.08, -0.15, 0.82), (-0.08, -0.22, 0.82), (0.02, -0.24, 0.82),
    ], 0.013, 16, chrome)
    _add_sphere("SpeedKnob", 0.026, 20, 14, loc=(0.02, -0.24, 0.82), mat=rubber)

    _add_tube("TiltLockLever", [
        (-0.20, 0.12, 0.64), (-0.20, 0.19, 0.64),
    ], 0.011, 14, chrome)
    _add_sphere("TiltLockKnob", 0.022, 18, 12, loc=(-0.20, 0.195, 0.64), mat=rubber)

    _add_lathe("StainlessMixingBowl", [
        (0.0, 0.152), (0.175, 0.152), (0.210, 0.190), (0.255, 0.300),
        (0.285, 0.450), (0.302, 0.575), (0.314, 0.592), (0.292, 0.596),
        (0.282, 0.560), (0.250, 0.410), (0.192, 0.215), (0.155, 0.176), (0.0, 0.174),
    ], 64, steel, loc=(bx, 0.0, 0.0))

    _add_tube("BowlSideHandle", [
        (bx, 0.285, 0.52),
        (bx, 0.375, 0.51),
        (bx, 0.390, 0.41),
        (bx, 0.365, 0.32),
        (bx, 0.250, 0.31),
    ], 0.017, 20, steel)

    _add_lathe("PlanetaryGearCollar", [
        (0.0, 0.620), (0.068, 0.620), (0.072, 0.680), (0.065, 0.720), (0.0, 0.720),
    ], 36, chrome, loc=(bx, 0.0, 0.0))

    _add_lathe("WhiskStemHub", [
        (0.0, 0.510), (0.026, 0.510), (0.032, 0.560), (0.022, 0.640), (0.0, 0.640),
    ], 28, chrome, loc=(bx, 0.0, 0.0))

    for i in range(4):
        ang = i * math.pi * 0.25
        ca, sa = math.cos(ang), math.sin(ang)
        pts = [
            (bx + 0.018 * ca, 0.018 * sa, 0.530),
            (bx + 0.095 * ca, 0.095 * sa, 0.420),
            (bx + 0.118 * ca, 0.118 * sa, 0.300),
            (bx + 0.075 * ca, 0.075 * sa, 0.220),
            (bx, 0.0, 0.205),
            (bx - 0.075 * ca, -0.075 * sa, 0.220),
            (bx - 0.118 * ca, -0.118 * sa, 0.300),
            (bx - 0.095 * ca, -0.095 * sa, 0.420),
            (bx - 0.018 * ca, -0.018 * sa, 0.530),
        ]
        _add_tube(f"WhiskWire_{i}", pts, 0.006, 12, chrome)

    _ground_scene()
