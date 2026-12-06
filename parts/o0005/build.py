"""Deterministic Blender 5.3.0 builder for o0005: Terracotta Bonsai Planter."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=14.0,
                  grain_amp=0.10, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.55, coat=0.0, coat_rough=0.14, tex_sz=96):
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
            orm_px[idx + 1] = max(0.04, min(0.98, roughness + val * 0.09))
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


def _add_sphere(name, r, segs, rings_n, loc, scale=(1.0, 1.0, 1.0), mat=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings_n, radius=r)
    for v in bm.verts:
        v.co.x *= scale[0]
        v.co.y *= scale[1]
        v.co.z *= scale[2]
    return _finish_mesh(bm, name, mat, loc=loc)


def _add_bevel_box(name, size, loc, bevel=0.010, segs=2, mat=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs, affect="EDGES", clamp_overlap=True)
    return _finish_mesh(bm, name, mat, loc=loc)


def _ground_scene():
    bpy.context.view_layer.update()
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    min_z = min((o.matrix_world @ Vector(c)).z for o in objs for c in o.bound_box)
    for o in objs:
        o.location.z -= min_z
    bpy.context.view_layer.update()


def build():
    terra = _pbr_textures(
        "GlazedTerracotta", (0.58, 0.24, 0.14), roughness=0.28, metallic=0.0,
        grain_scale=14.0, grain_amp=0.10, normal_strength=0.45, coat=0.52, coat_rough=0.12, tex_sz=96,
    )
    moss = _pbr_textures(
        "MossSoil", (0.20, 0.34, 0.12), roughness=0.86, metallic=0.0,
        grain_scale=28.0, grain_amp=0.16, normal_strength=0.75, tex_sz=96,
    )
    bark = _pbr_textures(
        "PineBark", (0.24, 0.16, 0.10), roughness=0.80, metallic=0.0,
        grain_scale=16.0, grain_amp=0.18, streak_x=0.7, streak_y=4.2,
        normal_strength=0.80, tex_sz=96,
    )
    foliage = _pbr_textures(
        "PineFoliage", (0.12, 0.32, 0.13), roughness=0.68, metallic=0.0,
        grain_scale=32.0, grain_amp=0.16, normal_strength=0.70, coat=0.15, coat_rough=0.35, tex_sz=96,
    )
    stone = _pbr_textures(
        "RiverStone", (0.34, 0.33, 0.31), roughness=0.64, metallic=0.02,
        grain_scale=18.0, grain_amp=0.12, normal_strength=0.55, tex_sz=64,
    )

    _add_lathe("BonsaiPot", [
        (0.0, 0.04), (0.34, 0.04), (0.40, 0.12), (0.43, 0.24),
        (0.45, 0.27), (0.40, 0.27), (0.37, 0.22), (0.0, 0.22),
    ], 48, terra)
    for i in range(4):
        a = math.pi * 0.25 + i * math.pi * 0.5
        _add_bevel_box(f"PotFoot_{i}", (0.09, 0.09, 0.06), loc=(0.28 * math.cos(a), 0.28 * math.sin(a), 0.03), bevel=0.01, segs=2, mat=terra)

    _add_sphere("MossMound", 0.39, 36, 18, loc=(0.0, 0.0, 0.21), scale=(1.0, 1.0, 0.22), mat=moss)
    for i, (rx, ry, sc) in enumerate(((0.18, 0.16, (0.07, 0.05, 0.04)), (-0.21, 0.11, (0.06, 0.05, 0.035)), (0.14, -0.20, (0.05, 0.04, 0.03)))):
        _add_sphere(f"RiverStone_{i}", 1.0, 16, 10, loc=(rx, ry, 0.27), scale=sc, mat=stone)

    trunk = [
        (0.0, 0.0, 0.22), (0.04, 0.02, 0.34), (0.10, -0.04, 0.48),
        (0.05, -0.06, 0.64), (-0.06, 0.02, 0.78), (-0.02, 0.05, 0.94), (0.04, 0.01, 1.08),
    ]
    _add_tube("BonsaiTrunk", trunk, [0.078, 0.066, 0.056, 0.048, 0.040, 0.032, 0.022], 24, bark)

    branches = [
        ([(0.08, -0.04, 0.50), (0.20, -0.09, 0.54), (0.31, -0.12, 0.58)], (0.32, -0.12, 0.63), (0.22, 0.18, 0.09)),
        ([(0.01, -0.03, 0.68), (-0.16, -0.10, 0.72), (-0.30, -0.14, 0.76)], (-0.31, -0.14, 0.81), (0.22, 0.18, 0.09)),
        ([(-0.04, 0.03, 0.84), (0.14, 0.14, 0.88), (0.25, 0.20, 0.91)], (0.26, 0.20, 0.96), (0.20, 0.16, 0.08)),
        ([(-0.01, 0.04, 0.96), (-0.14, 0.14, 1.00)], (-0.14, 0.14, 1.05), (0.19, 0.16, 0.08)),
    ]
    for i, (bpts, pad_loc, pad_scale) in enumerate(branches):
        _add_tube(f"Branch_{i}", bpts, [0.030 - 0.003 * i] * (len(bpts) - 1) + [0.014], 16, bark)
        _add_sphere(f"FoliagePad_{i}", 1.0, 28, 16, loc=pad_loc, scale=pad_scale, mat=foliage)
    _add_sphere("FoliageCrown", 1.0, 30, 18, loc=(0.04, 0.01, 1.14), scale=(0.25, 0.21, 0.10), mat=foliage)

    _ground_scene()
