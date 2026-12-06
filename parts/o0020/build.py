"""Deterministic Blender 5.3.0 builder for o0020: Storm Hurricane Oil Lantern."""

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
    enamel = _pbr_textures(
        "EnamelForestGreen", (0.09, 0.27, 0.16), roughness=0.22, metallic=0.12,
        grain_scale=14.0, grain_amp=0.06, normal_strength=0.28, coat=0.72, coat_rough=0.08, tex_sz=64,
    )
    brass = _pbr_textures(
        "AgedLanternBrass", (0.80, 0.60, 0.22), roughness=0.26, metallic=0.92,
        grain_scale=18.0, grain_amp=0.08, normal_strength=0.38, coat=0.28, coat_rough=0.14, tex_sz=64,
    )
    glass = _pbr_textures(
        "HurricaneGlassGlobe", (0.86, 0.92, 0.93), roughness=0.06, metallic=0.05,
        grain_scale=10.0, grain_amp=0.03, normal_strength=0.10, coat=0.92, coat_rough=0.04, tex_sz=64,
    )
    flame = _pbr_textures(
        "WickFlameCore", (1.0, 0.74, 0.26), roughness=0.20, metallic=0.0,
        grain_scale=8.0, grain_amp=0.05, normal_strength=0.10, tex_sz=64,
        emissive=(1.0, 0.68, 0.22), emissive_strength=2.2,
    )

    _add_lathe("EnamelFuelFount", [
        (0.0, 0.0), (0.245, 0.0), (0.258, 0.025), (0.256, 0.140),
        (0.245, 0.200), (0.195, 0.255), (0.138, 0.280), (0.0, 0.280),
    ], 56, enamel)

    _add_lathe("BrassFuelCap", [
        (0.0, -0.012), (0.030, -0.012), (0.032, 0.015), (0.026, 0.024), (0.0, 0.024),
    ], 24, brass, loc=(0.0, -0.175, 0.238), rot=(0.35, 0.0, 0.0))

    _add_lathe("BurnerGalleryCollar", [
        (0.0, 0.272), (0.146, 0.272), (0.156, 0.305), (0.148, 0.355),
        (0.128, 0.370), (0.0, 0.370),
    ], 48, brass)

    _add_lathe("WickAdjustWheel", [
        (0.0, -0.036), (0.008, -0.036), (0.008, -0.008), (0.028, -0.008), (0.028, 0.008), (0.0, 0.008),
    ], 24, brass, loc=(0.0, 0.168, 0.320), rot=(-math.pi * 0.5, 0.0, 0.0))

    _add_lathe("WickHolderCone", [
        (0.0, 0.360), (0.028, 0.360), (0.022, 0.405), (0.0, 0.405),
    ], 20, brass)

    _add_sphere("LanternFlame", 0.028, 18, 12, loc=(0.0, 0.0, 0.435), scale=(1.0, 1.0, 2.1), mat=flame)

    _add_lathe("GlassChimneyGlobe", [
        (0.0, 0.362), (0.118, 0.362), (0.160, 0.435), (0.192, 0.545),
        (0.186, 0.665), (0.148, 0.765), (0.124, 0.835), (0.0, 0.835),
    ], 52, glass)

    for side in (-1, 1):
        tube_pts = [
            (side * 0.220, 0.0, 0.200),
            (side * 0.268, 0.0, 0.275),
            (side * 0.278, 0.0, 0.460),
            (side * 0.268, 0.0, 0.675),
            (side * 0.230, 0.0, 0.835),
            (side * 0.165, 0.0, 0.925),
            (side * 0.110, 0.0, 0.955),
        ]
        _add_tube(f"SideAirTube_{side}", tube_pts, 0.020, 16, enamel)

    _add_lathe("VentedStormHood", [
        (0.0, 0.825), (0.132, 0.825), (0.165, 0.865), (0.142, 0.905),
        (0.208, 0.928), (0.204, 0.944), (0.148, 0.956), (0.125, 1.005),
        (0.088, 1.055), (0.036, 1.078), (0.0, 1.084),
    ], 48, enamel)

    ring_pts = [(0.206 * math.cos(2.0 * math.pi * i / 36), 0.206 * math.sin(2.0 * math.pi * i / 36), 0.560) for i in range(36)]
    _add_tube("GlobeGuardRing", ring_pts, 0.008, 12, brass, closed=True)
    for idx, ang_deg in enumerate((0.0, 90.0)):
        a = math.radians(ang_deg)
        ca, sa = math.cos(a), math.sin(a)
        _add_tube(f"GlobeGuardBrace_{idx}", [
            (0.142 * ca, 0.142 * sa, 0.355),
            (0.206 * ca, 0.206 * sa, 0.560),
            (0.138 * ca, 0.138 * sa, 0.835),
        ], 0.008, 12, brass)

    bail_pts = []
    for i in range(25):
        t = i / 24.0
        ang = t * math.pi
        x = 0.175 * math.cos(ang)
        z = 0.938 + 0.315 * math.sin(ang)
        bail_pts.append((x, 0.0, z))
    _add_tube("CarryBailHandle", bail_pts, 0.011, 14, brass)

    _ground_scene()
