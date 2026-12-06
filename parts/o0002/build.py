"""Deterministic Blender 5.3.0 builder for o0002: Brass Banker Desk Lamp."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=14.0,
                  grain_amp=0.06, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.38, coat=0.0, coat_rough=0.12, tex_sz=96, emissive=None):
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if coat > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = coat_rough
    if emissive is not None:
        bsdf.inputs["Emission Color"].default_value = (*emissive, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 1.6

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


def _finish_mesh(bm, name, mat, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), uv_scale=2.5, smooth=True):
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


def _ground_scene():
    bpy.context.view_layer.update()
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    min_z = min((o.matrix_world @ Vector(c)).z for o in objs for c in o.bound_box)
    for o in objs:
        o.location.z -= min_z
    bpy.context.view_layer.update()


def build():
    brass = _pbr_textures(
        "PolishedBrass", (0.85, 0.67, 0.25), roughness=0.20, metallic=0.93,
        grain_scale=16.0, grain_amp=0.06, streak_x=2.8, streak_y=0.7,
        normal_strength=0.38, coat=0.38, coat_rough=0.12, tex_sz=96,
    )
    bronze = _pbr_textures(
        "AntiqueBronze", (0.36, 0.26, 0.14), roughness=0.36, metallic=0.82,
        grain_scale=18.0, grain_amp=0.08, normal_strength=0.45, coat=0.20, coat_rough=0.20, tex_sz=96,
    )
    emerald = _pbr_textures(
        "EmeraldCasedGlass", (0.06, 0.44, 0.22), roughness=0.10, metallic=0.04,
        grain_scale=10.0, grain_amp=0.05, normal_strength=0.15, coat=0.85, coat_rough=0.05, tex_sz=96,
    )
    bulb = _pbr_textures(
        "WarmFilamentBulb", (1.0, 0.92, 0.72), roughness=0.18, metallic=0.0,
        grain_scale=8.0, grain_amp=0.03, normal_strength=0.10, coat=0.50, coat_rough=0.08,
        tex_sz=64, emissive=(1.0, 0.88, 0.58),
    )

    _add_lathe("PedestalBase", [
        (0.0, 0.0), (0.24, 0.0), (0.24, 0.025), (0.21, 0.05), (0.19, 0.065),
        (0.14, 0.085), (0.12, 0.10), (0.055, 0.12), (0.042, 0.14), (0.0, 0.14),
    ], 56, brass)
    _add_lathe("LampColumn", [
        (0.0, 0.12), (0.036, 0.12), (0.030, 0.22), (0.045, 0.26), (0.028, 0.30),
        (0.024, 0.56), (0.038, 0.60), (0.026, 0.64), (0.0, 0.64),
    ], 48, brass)

    arm_pts = []
    for i in range(29):
        t = i / 28.0
        ang = t * math.pi * 0.88
        arm_pts.append((0.16 * (1.0 - math.cos(ang)), 0.0, 0.62 + 0.20 * math.sin(ang)))
    _add_tube("GooseneckArm", arm_pts, 0.017, 28, brass)

    head = Vector((0.30, 0.0, 0.69))
    for side in (-1, 1):
        pts = [
            (head.x - 0.02, 0.0, head.z + 0.02),
            (head.x, side * 0.09, head.z + 0.02),
            (head.x + 0.01, side * 0.21, head.z - 0.01),
        ]
        _add_tube(f"ShadeArm_{side}", pts, 0.011, 20, bronze)
        _add_sphere(f"ShadeFinial_{side}", 0.024, 24, 16, loc=(head.x + 0.01, side * 0.22, head.z - 0.01), mat=brass)

    bm = bmesh.new()
    u_segs, v_segs = 36, 16
    length = 0.42
    r_out, r_in = 0.135, 0.122
    outer, inner = [], []
    for vi in range(v_segs + 1):
        y = -length / 2 + length * (vi / v_segs)
        ro, ri = [], []
        for ui in range(u_segs + 1):
            a = -0.15 * math.pi + 1.30 * math.pi * (ui / u_segs)
            ro.append(bm.verts.new((head.x + r_out * math.cos(a), y, head.z - 0.02 + r_out * math.sin(a))))
            ri.append(bm.verts.new((head.x + r_in * math.cos(a), y, head.z - 0.02 + r_in * math.sin(a))))
        outer.append(ro)
        inner.append(ri)
    for vi in range(v_segs):
        for ui in range(u_segs):
            bm.faces.new((outer[vi][ui], outer[vi][ui + 1], outer[vi + 1][ui + 1], outer[vi + 1][ui]))
            bm.faces.new((inner[vi][ui], inner[vi + 1][ui], inner[vi + 1][ui + 1], inner[vi][ui + 1]))
    for vi in range(v_segs):
        bm.faces.new((outer[vi][0], outer[vi + 1][0], inner[vi + 1][0], inner[vi][0]))
        bm.faces.new((outer[vi][u_segs], inner[vi][u_segs], inner[vi + 1][u_segs], outer[vi + 1][u_segs]))
    for ui in range(u_segs):
        bm.faces.new((outer[0][ui], inner[0][ui], inner[0][ui + 1], outer[0][ui + 1]))
        bm.faces.new((outer[v_segs][ui], outer[v_segs][ui + 1], inner[v_segs][ui + 1], inner[v_segs][ui]))
    _finish_mesh(bm, "EmeraldShade", emerald)

    _add_lathe("BulbSocket", [
        (0.0, -0.020), (0.026, -0.020), (0.026, 0.025), (0.0, 0.025),
    ], 24, bronze, loc=(head.x - 0.02, 0.0, head.z + 0.015), rot=(math.pi * 0.5, 0.0, 0.0))
    _add_sphere("LampBulb", 0.055, 28, 18, loc=(head.x, 0.0, head.z + 0.01), scale=(1.0, 1.4, 0.9), mat=bulb)
    _add_tube("PullChain", [(head.x - 0.04, 0.03, head.z + 0.01), (head.x - 0.04, 0.03, head.z - 0.22)], 0.004, 12, brass)
    _add_lathe("PullAcorn", [
        (0.0, 0.0), (0.016, 0.015), (0.018, 0.032), (0.008, 0.045), (0.0, 0.048),
    ], 22, brass, loc=(head.x - 0.04, 0.03, head.z - 0.25))

    _ground_scene()
