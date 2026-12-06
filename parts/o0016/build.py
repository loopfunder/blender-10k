"""Deterministic Blender 5.3.0 builder for o0016: Glass Honey Dipper Jar."""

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


def _add_lathe(name, profile, segs, mat, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), smooth=True):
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
    return _finish_mesh(bm, name, mat, loc=loc, rot=rot, smooth=smooth)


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
    glass = _pbr_textures(
        "ClearJarGlass", (0.85, 0.92, 0.91), roughness=0.06, metallic=0.05,
        grain_scale=10.0, grain_amp=0.03, normal_strength=0.12, coat=0.90, coat_rough=0.04, tex_sz=64,
    )
    honey = _pbr_textures(
        "GoldenAmberHoney", (0.84, 0.48, 0.06), roughness=0.08, metallic=0.0,
        grain_scale=9.0, grain_amp=0.08, normal_strength=0.18, coat=0.88, coat_rough=0.05, tex_sz=64,
    )
    cork = _pbr_textures(
        "NaturalCork", (0.64, 0.48, 0.30), roughness=0.86, metallic=0.0,
        grain_scale=30.0, grain_amp=0.18, normal_strength=0.62, tex_sz=64,
    )
    beech = _pbr_textures(
        "TurnedBeechwood", (0.76, 0.58, 0.36), roughness=0.40, metallic=0.0,
        grain_scale=12.0, grain_amp=0.14, streak_x=4.0, streak_y=0.7, normal_strength=0.38, coat=0.22, coat_rough=0.18, tex_sz=64,
    )

    jx, jy = -0.05, 0.0
    _add_lathe("HexGlassBody", [
        (0.0, 0.0), (0.215, 0.0), (0.232, 0.025), (0.232, 0.380),
        (0.185, 0.440), (0.145, 0.460), (0.130, 0.460), (0.168, 0.420),
        (0.212, 0.365), (0.212, 0.032), (0.0, 0.032),
    ], 6, glass, loc=(jx, jy, 0.0), smooth=False)

    _add_lathe("GlassThreadedNeck", [
        (0.128, 0.455), (0.142, 0.455), (0.146, 0.485), (0.160, 0.505),
        (0.158, 0.530), (0.132, 0.534), (0.128, 0.455),
    ], 64, glass, loc=(jx, jy, 0.0))

    _add_lathe("AmberHoneyFill", [
        (0.0, 0.030), (0.198, 0.030), (0.205, 0.350), (0.168, 0.385), (0.0, 0.388),
    ], 6, honey, loc=(jx, jy, 0.0), smooth=False)

    _add_lathe("NeckTwineWrap", [
        (0.142, 0.442), (0.156, 0.446), (0.156, 0.478), (0.142, 0.482), (0.142, 0.442),
    ], 56, cork, loc=(jx, jy, 0.0))

    _add_lathe("CorkStopper", [
        (0.0, 0.0), (0.112, 0.0), (0.126, 0.065), (0.132, 0.125),
        (0.122, 0.142), (0.0, 0.142),
    ], 56, cork, loc=(0.24, -0.14, 0.0))

    tilt = 0.28
    dipper_base = (jx + 0.04, 0.0, 0.24)
    dipper_profile = [
        (0.0, -0.055), (0.038, -0.045), (0.054, -0.032), (0.032, -0.020),
        (0.056, -0.006), (0.032, 0.008), (0.056, 0.022), (0.032, 0.036),
        (0.052, 0.050), (0.024, 0.064), (0.0, 0.064),
    ]
    _add_lathe("HoneyDipperGroovedHead", dipper_profile, 56, beech, loc=dipper_base, rot=(0.0, -tilt, 0.0))

    dx, dz = math.sin(-tilt), math.cos(-tilt)
    shaft_pts = [
        (dipper_base[0] + dx * 0.05, 0.0, dipper_base[2] + dz * 0.05),
        (dipper_base[0] + dx * 0.34, 0.0, dipper_base[2] + dz * 0.34),
        (dipper_base[0] + dx * 0.62, 0.0, dipper_base[2] + dz * 0.62),
    ]
    _add_tube("HoneyDipperShaft", shaft_pts, [0.018, 0.020, 0.022], 32, beech)
    _add_sphere("HoneyDipperFinial", 0.030, 28, 18, loc=shaft_pts[-1], mat=beech)

    _ground_scene()
