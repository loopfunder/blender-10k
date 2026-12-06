"""Deterministic Blender 5.3.0 builder for o0004: Bentwood Bistro Chair."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=10.0,
                  grain_amp=0.14, streak_x=4.0, streak_y=0.8,
                  normal_strength=0.45, coat=0.0, coat_rough=0.16, tex_sz=96):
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
            dx = (h_grid[y][xp] - h_grid[y][xm]) * 1.2
            dy = (h_grid[yp][x] - h_grid[ym][x]) * 1.2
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


def _add_tube(name, points, radii, segs, mat, closed=False):
    bm = bmesh.new()
    pts = [Vector(p) for p in points]
    n = len(pts)
    rings = []
    for i, p in enumerate(pts):
        t = (pts[(i + 1) % n] - pts[(i - 1) % n]).normalized() if closed else (pts[1] - pts[0]).normalized() if i == 0 else (pts[-1] - pts[-2]).normalized() if i == n - 1 else (pts[i + 1] - pts[i - 1]).normalized()
        up = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.92 else Vector((1.0, 0.0, 0.0))
        u = t.cross(up).normalized()
        v = t.cross(u).normalized()
        rad = radii[i] if isinstance(radii, (list, tuple)) else radii
        rings.append([bm.verts.new(p + (u * math.cos(2.0 * math.pi * s / segs) + v * math.sin(2.0 * math.pi * s / segs)) * rad) for s in range(segs)])
    for i in range(n if closed else n - 1):
        r0, r1 = rings[i], rings[(i + 1) % n]
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
    if not closed:
        c0, c1 = bm.verts.new(pts[0]), bm.verts.new(pts[-1])
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((c0, rings[0][sn], rings[0][s]))
            bm.faces.new((c1, rings[-1][s], rings[-1][sn]))
    return _finish_mesh(bm, name, mat)


def _add_sphere(name, r, segs, rings_n, loc, mat):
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
    wood = _pbr_textures(
        "BentBeechwood", (0.44, 0.24, 0.11), roughness=0.34, metallic=0.0,
        grain_scale=9.0, grain_amp=0.16, streak_x=4.5, streak_y=0.7,
        normal_strength=0.45, coat=0.38, coat_rough=0.15, tex_sz=96,
    )
    cane = _pbr_textures(
        "WovenCane", (0.72, 0.56, 0.30), roughness=0.66, metallic=0.0,
        grain_scale=24.0, grain_amp=0.14, streak_x=2.0, streak_y=2.0,
        normal_strength=0.65, tex_sz=96,
    )
    brass = _pbr_textures(
        "BrassFasteners", (0.82, 0.64, 0.24), roughness=0.24, metallic=0.92,
        grain_scale=16.0, grain_amp=0.06, normal_strength=0.35, coat=0.30, coat_rough=0.15, tex_sz=64,
    )
    dark_trim = _pbr_textures(
        "DarkStainedWood", (0.20, 0.10, 0.05), roughness=0.38, metallic=0.0,
        grain_scale=11.0, grain_amp=0.14, streak_x=4.0, streak_y=0.8,
        normal_strength=0.42, coat=0.32, coat_rough=0.16, tex_sz=64,
    )

    _add_lathe("SeatFrame", [
        (0.0, 0.64), (0.34, 0.64), (0.37, 0.66), (0.37, 0.70), (0.34, 0.72),
        (0.28, 0.72), (0.27, 0.69), (0.0, 0.69),
    ], 56, wood)
    _add_lathe("CaneInsert", [
        (0.0, 0.68), (0.285, 0.68), (0.285, 0.715), (0.0, 0.718),
    ], 48, cane)
    _add_tube("UnderSeatApron", [
        (0.32 * math.cos(2 * math.pi * i / 36), 0.32 * math.sin(2 * math.pi * i / 36), 0.64)
        for i in range(36)
    ], 0.016, 14, dark_trim, closed=True)

    for i in range(4):
        ang = math.pi * 0.25 + i * math.pi * 0.5
        c, s = math.cos(ang), math.sin(ang)
        pts = [(0.28 * c, 0.28 * s, 0.67), (0.31 * c, 0.31 * s, 0.44), (0.35 * c, 0.35 * s, 0.20), (0.38 * c, 0.38 * s, 0.0)]
        _add_tube(f"ChairLeg_{i}", pts, [0.025, 0.022, 0.020, 0.018], 20, wood)
        _add_sphere(f"LegCap_{i}", 0.020, 18, 12, loc=(0.38 * c, 0.38 * s, 0.015), mat=brass)

    ring_pts = [(0.335 * math.cos(2 * math.pi * i / 40), 0.335 * math.sin(2 * math.pi * i / 40), 0.27) for i in range(40)]
    _add_tube("StretcherRing", ring_pts, 0.015, 16, wood, closed=True)

    outer_pts = [(-0.27, -0.27, 0.02), (-0.27, -0.27, 0.40), (-0.27, -0.27, 0.68)]
    for i in range(1, 36):
        t = i / 36.0
        a = -0.46 * math.pi + 0.92 * math.pi * t
        outer_pts.append((-0.27 - 0.06 * math.cos(a), 0.27 * math.sin(a), 0.68 + 0.72 * max(0.0, math.cos(a)) ** 0.72))
    outer_pts += [(-0.27, 0.27, 0.68), (-0.27, 0.27, 0.40), (-0.27, 0.27, 0.02)]
    _add_tube("OuterBackArch", outer_pts, 0.024, 24, wood)

    inner_pts = [(-0.24, -0.16, 0.66)]
    for i in range(1, 32):
        t = i / 32.0
        a = -0.44 * math.pi + 0.88 * math.pi * t
        inner_pts.append((-0.24 - 0.07 * math.cos(a), 0.16 * math.sin(a), 0.68 + 0.56 * max(0.0, math.cos(a)) ** 0.78))
    inner_pts.append((-0.24, 0.16, 0.66))
    _add_tube("InnerBackLoop", inner_pts, 0.018, 22, wood)

    _add_tube("BackCrossbar", [(-0.29, -0.27, 0.96), (-0.30, 0.0, 0.96), (-0.29, 0.27, 0.96)], 0.014, 16, dark_trim)
    for side in (-1, 1):
        _add_sphere(f"BackBolt_{side}", 0.014, 14, 10, loc=(-0.29, side * 0.27, 0.68), mat=brass)

    _ground_scene()
