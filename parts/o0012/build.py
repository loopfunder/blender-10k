"""Deterministic Blender 5.3.0 builder for o0012: French Press Coffee Carafe."""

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


def _add_lathe(name, profile, segs, mat):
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
    return _finish_mesh(bm, name, mat)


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


def _ground_scene():
    bpy.context.view_layer.update()
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    min_z = min((o.matrix_world @ Vector(c)).z for o in objs for c in o.bound_box)
    for o in objs:
        o.location.z -= min_z
    bpy.context.view_layer.update()


def build():
    steel = _pbr_textures(
        "BrushedSteelFrame", (0.78, 0.80, 0.82), roughness=0.20, metallic=0.95,
        grain_scale=18.0, grain_amp=0.06, streak_x=3.0, streak_y=0.6,
        normal_strength=0.35, coat=0.28, coat_rough=0.12, tex_sz=64,
    )
    glass = _pbr_textures(
        "BorosilicateGlass", (0.82, 0.90, 0.91), roughness=0.06, metallic=0.05,
        grain_scale=8.0, grain_amp=0.02, normal_strength=0.10, coat=0.90, coat_rough=0.04, tex_sz=64,
    )
    bakelite = _pbr_textures(
        "PhenolicBlack", (0.07, 0.07, 0.078), roughness=0.32, metallic=0.04,
        grain_scale=16.0, grain_amp=0.06, normal_strength=0.35, coat=0.42, coat_rough=0.14, tex_sz=64,
    )
    coffee = _pbr_textures(
        "BrewedEspresso", (0.11, 0.055, 0.03), roughness=0.10, metallic=0.0,
        grain_scale=10.0, grain_amp=0.05, normal_strength=0.18, coat=0.75, coat_rough=0.06, tex_sz=64,
    )

    _add_lathe("StainlessBaseCradle", [
        (0.0, 0.0), (0.205, 0.0), (0.214, 0.022), (0.206, 0.058),
        (0.194, 0.095), (0.182, 0.095), (0.182, 0.036), (0.0, 0.036),
    ], 56, steel)

    _add_lathe("GlassCarafeVessel", [
        (0.0, 0.032), (0.184, 0.032), (0.186, 0.250), (0.186, 0.620),
        (0.188, 0.745), (0.198, 0.768), (0.178, 0.770), (0.172, 0.735),
        (0.172, 0.052), (0.0, 0.052),
    ], 56, glass)

    _add_lathe("CoffeeLiquidCore", [
        (0.0, 0.055), (0.170, 0.055), (0.170, 0.480), (0.0, 0.480),
    ], 40, coffee)

    _add_lathe("UpperCollarBand", [
        (0.184, 0.635), (0.197, 0.635), (0.197, 0.702), (0.184, 0.702), (0.184, 0.635),
    ], 56, steel)

    for i, ang_deg in enumerate((45.0, 135.0, 225.0, 315.0)):
        a = math.radians(ang_deg)
        r = 0.193
        x, y = r * math.cos(a), r * math.sin(a)
        _add_tube(f"FrameRib_{i}", [(x, y, 0.085), (x, y, 0.650)], 0.011, 14, steel)

    handle_pts = [
        (-0.190, 0.0, 0.670),
        (-0.265, 0.0, 0.672),
        (-0.328, 0.0, 0.630),
        (-0.348, 0.0, 0.540),
        (-0.350, 0.0, 0.390),
        (-0.335, 0.0, 0.250),
        (-0.295, 0.0, 0.165),
        (-0.235, 0.0, 0.145),
        (-0.186, 0.0, 0.165),
    ]
    _add_tube("CarafeHandle", handle_pts, 0.021, 22, bakelite, sx=0.8, sy=1.2)
    _add_tube("HandleLowerStrap", [(-0.190, 0.0, 0.075), (-0.190, 0.0, 0.185)], 0.012, 16, steel)

    _add_lathe("DomedSteelLid", [
        (0.0, 0.752), (0.180, 0.752), (0.198, 0.768), (0.196, 0.805),
        (0.145, 0.858), (0.068, 0.888), (0.028, 0.896), (0.0, 0.896),
    ], 56, steel)

    _add_tube("PlungerRod", [(0.0, 0.0, 0.470), (0.0, 0.0, 1.045)], 0.013, 20, steel)

    _add_lathe("PlungerKnob", [
        (0.0, 1.028), (0.038, 1.028), (0.068, 1.060), (0.066, 1.094),
        (0.038, 1.116), (0.0, 1.122),
    ], 48, bakelite)

    _ground_scene()
