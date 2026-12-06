"""Deterministic Blender 5.3.0 builder for o0007: Cast-Iron Dutch Oven."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=12.0,
                  grain_amp=0.06, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.6, coat=0.0, coat_rough=0.15, tex_sz=128):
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
            n1 = noise.fractal(p, 0.9, 2.1, 3)
            n2 = noise.noise(p * 2.7)
            val = 0.65 * n1 + 0.35 * n2
            h_grid[y][x] = val
            idx = (y * tex_sz + x) * 4
            shade = 1.0 + val * grain_amp * 2.0
            alb_px[idx] = max(0.0, min(1.0, base_rgb[0] * shade))
            alb_px[idx + 1] = max(0.0, min(1.0, base_rgb[1] * shade))
            alb_px[idx + 2] = max(0.0, min(1.0, base_rgb[2] * shade))
            alb_px[idx + 3] = 1.0

            r_val = max(0.04, min(0.98, roughness + val * 0.08))
            orm_px[idx] = 1.0
            orm_px[idx + 1] = r_val
            orm_px[idx + 2] = metallic
            orm_px[idx + 3] = 1.0

    for y in range(tex_sz):
        ym = (y - 1) % tex_sz
        yp = (y + 1) % tex_sz
        for x in range(tex_sz):
            xm = (x - 1) % tex_sz
            xp = (x + 1) % tex_sz
            dx = (h_grid[y][xp] - h_grid[y][xm]) * 1.4
            dy = (h_grid[yp][x] - h_grid[ym][x]) * 1.4
            nv = Vector((-dx, -dy, 1.0)).normalized()
            idx = (y * tex_sz + x) * 4
            nrm_px[idx] = 0.5 + 0.5 * nv.x
            nrm_px[idx + 1] = 0.5 + 0.5 * nv.y
            nrm_px[idx + 2] = 0.5 + 0.5 * nv.z
            nrm_px[idx + 3] = 1.0

    alb.pixels.foreach_set(alb_px)
    orm.pixels.foreach_set(orm_px)
    nrm.pixels.foreach_set(nrm_px)

    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.image = alb
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    t_orm = nt.nodes.new("ShaderNodeTexImage")
    t_orm.image = orm
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    t_nrm = nt.nodes.new("ShaderNodeTexImage")
    t_nrm.image = nrm
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = normal_strength
    nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _finish_mesh(bm, name, mat, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0),
                 uv_scale=2.2, smooth=True):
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
            ring = []
            for s in range(segs):
                a = 2.0 * math.pi * s / segs
                ring.append(bm.verts.new((r * math.cos(a), r * math.sin(a), z)))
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
    return _finish_mesh(bm, name, mat, loc=loc, rot=rot)


def _add_tube(name, points, radii, segs, mat, closed=False):
    bm = bmesh.new()
    pts = [Vector(p) for p in points]
    n = len(pts)
    rings = []
    for i, p in enumerate(pts):
        if closed:
            t = (pts[(i + 1) % n] - pts[(i - 1) % n]).normalized()
        elif i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == n - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[i + 1] - pts[i - 1]).normalized()
        up = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.92 else Vector((1.0, 0.0, 0.0))
        u = t.cross(up).normalized()
        v = t.cross(u).normalized()
        rad = radii[i] if isinstance(radii, (list, tuple)) else radii
        ring = []
        for s in range(segs):
            a = 2.0 * math.pi * s / segs
            ring.append(bm.verts.new(p + (u * math.cos(a) + v * math.sin(a)) * rad))
        rings.append(ring)
    limit = n if closed else n - 1
    for i in range(limit):
        r0, r1 = rings[i], rings[(i + 1) % n]
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
    if not closed:
        c0 = bm.verts.new(pts[0])
        c1 = bm.verts.new(pts[-1])
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((c0, rings[0][sn], rings[0][s]))
            bm.faces.new((c1, rings[-1][s], rings[-1][sn]))
    return _finish_mesh(bm, name, mat)


def _add_bevel_box(name, size, loc, rot=(0.0, 0.0, 0.0), bevel=0.008, segs=2, mat=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs, affect="EDGES", clamp_overlap=True)
    return _finish_mesh(bm, name, mat, loc=loc, rot=rot)


def _ground_scene():
    bpy.context.view_layer.update()
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    min_z = min((o.matrix_world @ Vector(c)).z for o in objs for c in o.bound_box)
    for o in objs:
        o.location.z -= min_z
    bpy.context.view_layer.update()


def build():
    enamel = _pbr_textures(
        "BurgundyEnamelCastIron", (0.50, 0.042, 0.052), roughness=0.20, metallic=0.04,
        grain_scale=18.0, grain_amp=0.06, streak_x=1.4, streak_y=1.0,
        normal_strength=0.32, coat=0.62, coat_rough=0.12, tex_sz=128,
    )
    iron = _pbr_textures(
        "SeasonedCastIron", (0.045, 0.045, 0.048), roughness=0.62, metallic=0.35,
        grain_scale=18.0, grain_amp=0.14, normal_strength=0.85, tex_sz=128,
    )
    trim = _pbr_textures(
        "CharcoalEnamelTrim", (0.08, 0.078, 0.082), roughness=0.30, metallic=0.12,
        grain_scale=14.0, grain_amp=0.08, normal_strength=0.70, coat=0.45, coat_rough=0.16, tex_sz=96,
    )
    brass = _pbr_textures(
        "BrushedBrass", (0.82, 0.62, 0.24), roughness=0.24, metallic=0.92,
        grain_scale=16.0, grain_amp=0.07, streak_x=3.0, streak_y=0.6,
        normal_strength=0.50, coat=0.35, coat_rough=0.14, tex_sz=96,
    )
    bronze = _pbr_textures(
        "DarkBronzeHardware", (0.24, 0.16, 0.10), roughness=0.34, metallic=0.85,
        grain_scale=14.0, grain_amp=0.08, normal_strength=0.55, coat=0.22, coat_rough=0.20, tex_sz=96,
    )

    # 1. Base ring resting at Z = 0
    _add_lathe("CastIronBaseRing", [
        (0.0, 0.0), (0.285, 0.0), (0.290, 0.012), (0.286, 0.026),
        (0.260, 0.026), (0.250, 0.014), (0.0, 0.014),
    ], 48, iron)

    # 2. Main flared cast-iron enameled vessel body
    _add_lathe("PotBodyEnamel", [
        (0.0, 0.012), (0.282, 0.012), (0.306, 0.042), (0.318, 0.100),
        (0.326, 0.180), (0.334, 0.260), (0.340, 0.318), (0.336, 0.334),
        (0.305, 0.334), (0.298, 0.280), (0.282, 0.060), (0.0, 0.045),
    ], 48, enamel)

    # 3. Seasoned cast-iron rim collar
    _add_lathe("CastIronRimCollar", [
        (0.302, 0.322), (0.345, 0.322), (0.353, 0.336),
        (0.352, 0.350), (0.328, 0.353), (0.304, 0.344), (0.302, 0.322),
    ], 48, iron)

    # 4. Sculpted loop handles & bolsters on +/-X sides
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        _add_bevel_box(
            f"HandleBolster_{side}", (0.063, 0.274, 0.068),
            loc=(sgn * 0.304, 0.0, 0.262), bevel=0.014, segs=3, mat=trim,
        )
        pts = []
        rads = []
        steps = 19
        for i in range(steps):
            t = i / (steps - 1)
            ang = -0.45 * math.pi + 0.90 * math.pi * t
            x = sgn * (0.308 + 0.125 * math.cos(ang))
            y = 0.124 * math.sin(ang)
            z = 0.266 + 0.012 * math.cos(ang)
            pts.append((x, y, z))
            rads.append(0.019 + 0.004 * (1.0 - abs(2.0 * t - 1.0)))
        _add_tube(f"HandleLoop_{side}", pts, rads, 18, enamel)

    # 5. Concentric stepped dome lid
    _add_lathe("LidConcentricDome", [
        (0.300, 0.346), (0.348, 0.346), (0.354, 0.358), (0.346, 0.370),
        (0.312, 0.380), (0.292, 0.386), (0.284, 0.396), (0.252, 0.404),
        (0.232, 0.409), (0.224, 0.418), (0.184, 0.425), (0.158, 0.428),
        (0.148, 0.433), (0.066, 0.434), (0.0, 0.434),
    ], 48, enamel)

    # 6. Four lid alignment lugs around rim
    for k in range(4):
        ang = math.pi * 0.25 + k * math.pi * 0.5
        _add_bevel_box(
            f"LidAlignmentLug_{k}", (0.028, 0.028, 0.016),
            loc=(0.346 * math.cos(ang), 0.346 * math.sin(ang), 0.356),
            rot=(0.0, 0.0, ang), bevel=0.004, segs=2, mat=iron,
        )

    # 7. Lid center boss, washer, brass stem, crown, and bronze cap
    _add_lathe("LidCenterBoss", [
        (0.0, 0.428), (0.066, 0.428), (0.066, 0.440), (0.056, 0.446), (0.0, 0.446),
    ], 36, trim)
    _add_lathe("BrassKnobWasher", [
        (0.0, 0.437), (0.051, 0.437), (0.051, 0.450), (0.045, 0.454), (0.0, 0.454),
    ], 36, bronze)
    _add_lathe("BrassKnobStem", [
        (0.0, 0.448), (0.042, 0.448), (0.032, 0.464), (0.026, 0.482),
        (0.036, 0.500), (0.0, 0.500),
    ], 36, brass)
    _add_lathe("BrassKnobCrown", [
        (0.0, 0.492), (0.038, 0.492), (0.070, 0.505), (0.075, 0.522),
        (0.068, 0.538), (0.038, 0.547), (0.0, 0.547),
    ], 40, brass)
    _add_lathe("BrassKnobCap", [
        (0.0, 0.544), (0.025, 0.544), (0.023, 0.551), (0.012, 0.554), (0.0, 0.554),
    ], 28, bronze)

    _ground_scene()
