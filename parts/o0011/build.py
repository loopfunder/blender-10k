"""Deterministic Blender 5.3.0 builder for o0011: Copper Saucepan with Lid."""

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


def _add_lathe(name, profile, segs, mat, loc=(0.0, 0.0, 0.0)):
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
    return _finish_mesh(bm, name, mat, loc=loc)


def _add_tube(name, points, radii, segs, mat, closed=False, sx=1.0, sy=1.0):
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
        rings.append([bm.verts.new(p + (u * (math.cos(2.0 * math.pi * s / segs) * sx) + v * (math.sin(2.0 * math.pi * s / segs) * sy)) * rad) for s in range(segs)])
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
    copper = _pbr_textures(
        "HammeredCopper", (0.86, 0.43, 0.24), roughness=0.22, metallic=0.94,
        grain_scale=22.0, grain_amp=0.07, normal_strength=0.52, coat=0.28, coat_rough=0.14, tex_sz=64,
    )
    iron = _pbr_textures(
        "SeasonedCastIron", (0.11, 0.11, 0.12), roughness=0.48, metallic=0.78,
        grain_scale=26.0, grain_amp=0.10, normal_strength=0.45, tex_sz=64,
    )
    steel = _pbr_textures(
        "InductionSteel", (0.76, 0.78, 0.80), roughness=0.22, metallic=0.92,
        grain_scale=18.0, grain_amp=0.05, normal_strength=0.32, coat=0.22, coat_rough=0.14, tex_sz=64,
    )

    cx = 0.18
    _add_lathe("InductionBaseDisc", [
        (0.0, 0.0), (0.215, 0.0), (0.222, 0.016), (0.0, 0.016),
    ], 56, steel, loc=(cx, 0.0, 0.0))

    _add_lathe("CopperPanVessel", [
        (0.0, 0.012), (0.218, 0.012), (0.242, 0.036), (0.252, 0.120),
        (0.258, 0.240), (0.265, 0.312), (0.282, 0.328), (0.278, 0.340),
        (0.244, 0.340), (0.236, 0.295), (0.230, 0.055), (0.205, 0.034), (0.0, 0.034),
    ], 64, copper, loc=(cx, 0.0, 0.0))

    _add_sphere("HandleMountPlate", 1.0, 24, 14, loc=(cx - 0.252, 0.0, 0.245), scale=(0.020, 0.058, 0.036), mat=iron)
    for side in (-1, 1):
        _add_sphere(f"HandleRivet_{side}", 0.014, 16, 10, loc=(cx - 0.258, side * 0.036, 0.246), mat=copper)

    handle_pts = [
        (cx - 0.255, 0.0, 0.246),
        (cx - 0.330, 0.0, 0.268),
        (cx - 0.430, 0.0, 0.296),
        (cx - 0.540, 0.0, 0.325),
        (cx - 0.640, 0.0, 0.352),
    ]
    handle_rads = [0.022, 0.019, 0.018, 0.019, 0.021]
    _add_tube("CastIronHandle", handle_pts, handle_rads, 24, iron, sx=1.35, sy=0.65)

    loop_pts = [
        (cx - 0.635, 0.0, 0.352),
        (cx - 0.665, 0.026, 0.359),
        (cx - 0.700, 0.0, 0.367),
        (cx - 0.665, -0.026, 0.359),
    ]
    _add_tube("HandleHangLoop", loop_pts, 0.010, 18, iron, closed=True)

    _add_lathe("DomedCopperLid", [
        (0.0, 0.322), (0.234, 0.322), (0.236, 0.338), (0.270, 0.340),
        (0.272, 0.354), (0.230, 0.376), (0.145, 0.422), (0.055, 0.448), (0.0, 0.454),
    ], 64, copper, loc=(cx, 0.0, 0.0))

    lid_arch = [
        (cx, -0.075, 0.428),
        (cx, -0.072, 0.478),
        (cx, -0.042, 0.528),
        (cx, 0.0, 0.544),
        (cx, 0.042, 0.528),
        (cx, 0.072, 0.478),
        (cx, 0.075, 0.428),
    ]
    _add_tube("LidArchHandle", lid_arch, 0.014, 22, iron, sx=1.2, sy=0.8)
    for side in (-1, 1):
        _add_sphere(f"LidRivet_{side}", 0.016, 16, 10, loc=(cx, side * 0.074, 0.428), mat=copper)

    _ground_scene()
