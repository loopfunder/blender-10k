"""Deterministic Blender 5.3.0 builder for o0017: Lever Espresso Machine."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=12.0,
                  grain_amp=0.06, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.5, coat=0.0, coat_rough=0.14, tex_sz=128, dial=False):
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
            idx = (y * tex_sz + x) * 4
            if dial:
                dx = u - 0.5
                dy = v - 0.5
                r = math.hypot(dx, dy)
                ang = math.atan2(dy, dx)
                c = (0.94, 0.91, 0.84)
                if 0.36 < r < 0.42:
                    if -2.2 < ang < -0.8:
                        c = (0.14, 0.48, 0.22)
                    elif 0.5 < ang < 1.8:
                        c = (0.68, 0.14, 0.12)
                    else:
                        c = (0.20, 0.19, 0.17)
                elif 0.30 < r < 0.36 and abs((ang * 12.0) % 1.0 - 0.5) < 0.08:
                    c = (0.12, 0.11, 0.10)
                elif r < 0.04 or (r < 0.32 and abs(ang - 0.95) < 0.05):
                    c = (0.12, 0.10, 0.09)
                alb_px[idx], alb_px[idx + 1], alb_px[idx + 2], alb_px[idx + 3] = c[0], c[1], c[2], 1.0
                orm_px[idx], orm_px[idx + 1], orm_px[idx + 2], orm_px[idx + 3] = 1.0, roughness, metallic, 1.0
                h_grid[y][x] = 0.0
            else:
                p = Vector((u * grain_scale * streak_x + seed_off,
                            v * grain_scale * streak_y + seed_off * 0.7,
                            seed_off * 0.3))
                n1 = noise.fractal(p, 0.9, 2.1, 3)
                n2 = noise.noise(p * 2.7)
                val = 0.65 * n1 + 0.35 * n2
                h_grid[y][x] = val
                shade = 1.0 + val * grain_amp * 2.0
                alb_px[idx] = max(0.0, min(1.0, base_rgb[0] * shade))
                alb_px[idx + 1] = max(0.0, min(1.0, base_rgb[1] * shade))
                alb_px[idx + 2] = max(0.0, min(1.0, base_rgb[2] * shade))
                alb_px[idx + 3] = 1.0
                r_val = max(0.04, min(0.98, roughness + val * 0.08))
                orm_px[idx], orm_px[idx + 1], orm_px[idx + 2], orm_px[idx + 3] = 1.0, r_val, metallic, 1.0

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
                 uv_scale=2.5, planar_dial=False, smooth=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        face.smooth = smooth
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if planar_dial:
                loop[uv_layer].uv = (co.x / 0.11 + 0.5, co.y / 0.11 + 0.5)
            elif az >= ax and az >= ay:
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


def _add_lathe(name, profile, segs, mat, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), planar_dial=False):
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
    return _finish_mesh(bm, name, mat, loc=loc, rot=rot, planar_dial=planar_dial)


def _add_stadium_lathe(name, straight_x, profile, segs_arc, mat):
    """Revolve (radius, z) profile around a stadium/racetrack footprint elongated along X."""
    bm = bmesh.new()
    pts_2d = []
    n_arc = segs_arc
    for i in range(n_arc + 1):
        a = -math.pi * 0.5 + math.pi * (i / n_arc)
        pts_2d.append((straight_x, math.cos(a), math.sin(a)))
    for i in range(n_arc + 1):
        a = math.pi * 0.5 + math.pi * (i / n_arc)
        pts_2d.append((-straight_x, math.cos(a), math.sin(a)))
    rings = []
    for r, z in profile:
        if r <= 1e-5:
            rings.append([bm.verts.new((0.0, 0.0, z))])
        else:
            rings.append([bm.verts.new((ox + r * cx, r * cy, z)) for ox, cx, cy in pts_2d])
    m = len(pts_2d)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        if len(r0) == 1 and len(r1) > 1:
            for s in range(m):
                bm.faces.new((r0[0], r1[(s + 1) % m], r1[s]))
        elif len(r0) > 1 and len(r1) == 1:
            for s in range(m):
                bm.faces.new((r0[s], r0[(s + 1) % m], r1[0]))
        elif len(r0) > 1 and len(r1) > 1:
            for s in range(m):
                sn = (s + 1) % m
                bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
    return _finish_mesh(bm, name, mat)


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


def _add_bevel_box(name, size, loc, rot=(0.0, 0.0, 0.0), bevel=0.004, segs=2, mat=None):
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
    chrome = _pbr_textures(
        "PolishedChrome", (0.86, 0.88, 0.90), roughness=0.08, metallic=0.98,
        grain_scale=18.0, grain_amp=0.04, normal_strength=0.25, coat=0.45, coat_rough=0.06, tex_sz=128,
    )
    brass = _pbr_textures(
        "AgedBrass", (0.82, 0.62, 0.22), roughness=0.22, metallic=0.92,
        grain_scale=16.0, grain_amp=0.07, streak_x=2.8, streak_y=0.7,
        normal_strength=0.42, coat=0.35, coat_rough=0.14, tex_sz=96,
    )
    gunmetal = _pbr_textures(
        "BluedGunmetal", (0.14, 0.16, 0.19), roughness=0.32, metallic=0.86,
        grain_scale=16.0, grain_amp=0.08, normal_strength=0.45, coat=0.25, coat_rough=0.18, tex_sz=96,
    )
    cast_iron = _pbr_textures(
        "CastIronBase", (0.06, 0.062, 0.066), roughness=0.58, metallic=0.38,
        grain_scale=22.0, grain_amp=0.14, normal_strength=0.82, tex_sz=128,
    )
    walnut = _pbr_textures(
        "OiledWalnut", (0.28, 0.14, 0.065), roughness=0.34, metallic=0.0,
        grain_scale=9.0, grain_amp=0.18, streak_x=4.5, streak_y=0.7,
        normal_strength=0.55, coat=0.34, coat_rough=0.16, tex_sz=128,
    )
    dial_mat = _pbr_textures(
        "PressureGaugeDial", (0.94, 0.91, 0.84), roughness=0.30, metallic=0.05,
        normal_strength=0.15, coat=0.55, coat_rough=0.06, tex_sz=128, dial=True,
    )
    sight_glass = _pbr_textures(
        "SightGlass", (0.16, 0.34, 0.36), roughness=0.10, metallic=0.12,
        grain_scale=8.0, grain_amp=0.05, normal_strength=0.20, coat=0.75, coat_rough=0.05, tex_sz=64,
    )

    # 1. Four rubber/gunmetal feet + stepped cast-iron plinth + brass trim molding
    for fx in (-0.21, 0.21):
        for fy in (-0.15, 0.15):
            _add_lathe(f"BaseFoot_{fx:.2f}_{fy:.2f}", [
                (0.0, 0.0), (0.042, 0.0), (0.040, 0.018), (0.030, 0.034), (0.0, 0.034),
            ], 24, gunmetal, loc=(fx, fy, 0.0))

    _add_stadium_lathe("CastIronPlinthBase", 0.155, [
        (0.0, 0.026), (0.205, 0.026), (0.212, 0.045), (0.215, 0.072),
        (0.205, 0.088), (0.190, 0.132), (0.175, 0.148), (0.0, 0.148),
    ], 18, cast_iron)
    _add_stadium_lathe("BaseBrassMolding", 0.155, [
        (0.206, 0.064), (0.223, 0.064), (0.223, 0.080), (0.210, 0.084), (0.204, 0.074),
    ], 18, brass)

    # 2. Chrome boiler + brass base flange + bolts + filler cap + walnut finial
    bx = -0.105
    _add_lathe("BoilerBaseFlange", [
        (0.0, 0.135), (0.176, 0.135), (0.176, 0.164), (0.164, 0.178), (0.0, 0.178),
    ], 40, brass, loc=(bx, 0.0, 0.0))
    for k, ang_deg in enumerate((45, 135, 225, 315)):
        ang = math.radians(ang_deg)
        _add_lathe(f"FlangeBolt_{ang_deg}", [
            (0.0, -0.011), (0.008, -0.011), (0.008, 0.011), (0.0, 0.011),
        ], 6, brass, loc=(bx + 0.165 * math.cos(ang), 0.165 * math.sin(ang), 0.158))

    _add_lathe("ChromeBoilerBody", [
        (0.0, 0.168), (0.158, 0.168), (0.159, 0.540), (0.152, 0.610),
        (0.128, 0.668), (0.086, 0.712), (0.055, 0.728), (0.0, 0.728),
    ], 44, chrome, loc=(bx, 0.0, 0.0))

    _add_lathe("BoilerFillerCapBrass", [
        (0.0, 0.720), (0.072, 0.720), (0.072, 0.750), (0.056, 0.775), (0.042, 0.790), (0.0, 0.790),
    ], 36, brass, loc=(bx, 0.0, 0.0))
    for k in range(6):
        ang = k * math.pi / 3.0
        _add_bevel_box(
            f"CapRib_{k}", (0.014, 0.012, 0.024),
            loc=(bx + 0.068 * math.cos(ang), 0.068 * math.sin(ang), 0.738),
            rot=(0.0, 0.0, ang), bevel=0.003, segs=2, mat=brass,
        )
    _add_lathe("BoilerCapWalnutFinial", [
        (0.0, 0.782), (0.032, 0.782), (0.048, 0.804), (0.046, 0.824),
        (0.026, 0.836), (0.0, 0.836),
    ], 32, walnut, loc=(bx, 0.0, 0.0))

    # 3. Grouphead bridge, bell, piston rod, lever fulcrum tower, fork plates & walnut handle
    gx = 0.135
    _add_lathe("GroupBridgeFlange", [
        (0.0, -0.018), (0.068, -0.018), (0.068, 0.018), (0.0, 0.018),
    ], 28, brass, loc=(0.030, 0.0, 0.505), rot=(0.0, math.pi * 0.5, 0.0))
    _add_lathe("GroupBridgeNeck", [
        (0.0, -0.078), (0.058, -0.078), (0.058, 0.078), (0.0, 0.078),
    ], 28, chrome, loc=(0.035, 0.0, 0.505), rot=(0.0, math.pi * 0.5, 0.0))

    _add_lathe("ChromeGroupheadBell", [
        (0.0, 0.390), (0.078, 0.390), (0.098, 0.420), (0.088, 0.460),
        (0.084, 0.585), (0.092, 0.625), (0.078, 0.648), (0.0, 0.648),
    ], 36, chrome, loc=(gx, 0.0, 0.0))
    _add_lathe("GroupBrassCollarTop", [
        (0.0, 0.604), (0.084, 0.604), (0.084, 0.630), (0.0, 0.630),
    ], 36, brass, loc=(gx, 0.0, 0.0))
    _add_lathe("GroupPistonRod", [
        (0.0, -0.078), (0.016, -0.078), (0.016, 0.078), (0.0, 0.078),
    ], 20, chrome, loc=(gx, 0.0, 0.705))
    _add_bevel_box("PistonClevisHead", (0.044, 0.052, 0.038), loc=(gx, 0.0, 0.775), bevel=0.004, segs=2, mat=gunmetal)
    _add_bevel_box("LeverFulcrumTower", (0.034, 0.044, 0.144), loc=(gx + 0.048, 0.0, 0.710), bevel=0.004, segs=2, mat=chrome)
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        _add_bevel_box(f"LeverForkPlate_{side}", (0.116, 0.012, 0.036), loc=(gx + 0.024, sgn * 0.022, 0.775), bevel=0.003, segs=2, mat=gunmetal)
    for p_idx, px in enumerate((gx, gx + 0.048)):
        _add_lathe(f"LeverBrassPin_{p_idx}", [
            (0.0, -0.038), (0.012, -0.038), (0.012, 0.038), (0.0, 0.038),
        ], 18, brass, loc=(px, 0.0, 0.775), rot=(math.pi * 0.5, 0.0, 0.0))

    lever_pts = [
        (gx + 0.065, 0.0, 0.768),
        (gx + 0.010, 0.0, 0.815),
        (gx - 0.070, 0.0, 0.865),
        (gx - 0.155, 0.0, 0.892),
        (gx - 0.240, 0.0, 0.902),
    ]
    _add_tube("ChromePullLeverArm", lever_pts, [0.016, 0.015, 0.014, 0.013, 0.012], 20, chrome)
    h_ang = math.radians(-82.0)  # +Z tilts toward -X and +Z (+14 deg up)
    _add_lathe("LeverHandleBrassFerrule", [
        (0.0, -0.014), (0.023, -0.014), (0.023, 0.014), (0.0, 0.014),
    ], 20, brass, loc=(gx - 0.245, 0.0, 0.902), rot=(0.0, h_ang, 0.0))
    _add_lathe("LeverWalnutHandle", [
        (0.0, 0.0), (0.022, 0.0), (0.036, 0.080), (0.035, 0.175), (0.024, 0.222), (0.0, 0.222),
    ], 24, walnut, loc=(gx - 0.250, 0.0, 0.903), rot=(0.0, h_ang, 0.0))
    p_x = (gx - 0.250) + 0.220 * math.sin(h_ang)
    p_z = 0.903 + 0.220 * math.cos(h_ang)
    _add_lathe("LeverBrassPommel", [
        (0.0, -0.008), (0.024, -0.008), (0.020, 0.008), (0.0, 0.014),
    ], 20, brass, loc=(p_x, 0.0, p_z), rot=(0.0, h_ang, 0.0))

    # 4. Portafilter basket, spouts & walnut handle
    _add_lathe("PortafilterBasket", [
        (0.0, 0.312), (0.076, 0.312), (0.090, 0.355), (0.088, 0.398), (0.0, 0.398),
    ], 36, chrome, loc=(gx, 0.0, 0.0))
    _add_lathe("PortafilterSpoutHub", [
        (0.0, -0.017), (0.026, -0.017), (0.026, 0.017), (0.0, 0.017),
    ], 20, chrome, loc=(gx, 0.0, 0.300))
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        _add_tube(f"EspressoSpout_{side}", [
            (gx, sgn * 0.012, 0.296),
            (gx + 0.004, sgn * 0.034, 0.285),
            (gx + 0.008, sgn * 0.052, 0.256),
        ], [0.010, 0.008, 0.007], 16, chrome)

    _add_lathe("PortafilterStem", [
        (0.0, -0.036), (0.019, -0.036), (0.019, 0.036), (0.0, 0.036),
    ], 20, chrome, loc=(gx + 0.105, 0.0, 0.358), rot=(0.0, math.pi * 0.5, 0.0))
    _add_lathe("PortafilterBrassFerrule", [
        (0.0, -0.014), (0.025, -0.014), (0.025, 0.014), (0.0, 0.014),
    ], 20, brass, loc=(gx + 0.145, 0.0, 0.358), rot=(0.0, math.pi * 0.5, 0.0))
    _add_lathe("PortafilterWalnutHandle", [
        (0.0, 0.0), (0.022, 0.0), (0.034, 0.095), (0.033, 0.200), (0.024, 0.244), (0.0, 0.244),
    ], 24, walnut, loc=(gx + 0.155, 0.0, 0.358), rot=(0.0, math.pi * 0.55, 0.0))
    _add_lathe("PortafilterBrassEndcap", [
        (0.0, -0.008), (0.024, -0.008), (0.018, 0.008), (0.0, 0.012),
    ], 20, brass, loc=(gx + 0.398, 0.0, 0.320), rot=(0.0, math.pi * 0.55, 0.0))

    # 5. Pressure gauge (front-left of boiler facing +X/+Y)
    _add_tube("GaugeStemPipe", [(bx + 0.095, 0.080, 0.648), (bx + 0.125, 0.120, 0.665)], 0.012, 16, brass)
    g_loc = (bx + 0.135, 0.135, 0.675)
    g_rot = (math.pi * 0.5, 0.0, math.radians(-50.0))
    _add_lathe("PressureGaugeBezel", [
        (0.0, -0.028), (0.060, -0.028), (0.060, 0.018), (0.052, 0.030), (0.0, 0.030),
    ], 32, brass, loc=g_loc, rot=g_rot)
    _add_lathe("PressureGaugeFace", [
        (0.0, -0.024), (0.052, -0.024), (0.052, 0.008), (0.0, 0.008),
    ], 32, dial_mat, loc=(g_loc[0] + 0.014, g_loc[1] + 0.012, g_loc[2]), rot=g_rot, planar_dial=True)

    # 6. Steam valve, knob, wand & nozzle on +Y side
    _add_lathe("SteamValveTurret", [
        (0.0, -0.035), (0.028, -0.035), (0.026, 0.020), (0.020, 0.048), (0.0, 0.048),
    ], 24, brass, loc=(bx + 0.030, 0.155, 0.640), rot=(-math.pi * 0.35, 0.0, 0.0))
    _add_lathe("SteamValveWalnutKnob", [
        (0.0, -0.016), (0.032, -0.016), (0.036, 0.002), (0.028, 0.016), (0.0, 0.016),
    ], 24, walnut, loc=(bx + 0.030, 0.195, 0.665), rot=(-math.pi * 0.35, 0.0, 0.0))
    _add_lathe("SteamKnobBrassCap", [
        (0.0, -0.004), (0.015, -0.004), (0.015, 0.004), (0.0, 0.004),
    ], 18, brass, loc=(bx + 0.030, 0.210, 0.675), rot=(-math.pi * 0.35, 0.0, 0.0))

    wand_pts = [
        (bx + 0.030, 0.165, 0.625),
        (bx + 0.055, 0.205, 0.560),
        (bx + 0.085, 0.215, 0.450),
        (bx + 0.145, 0.200, 0.320),
        (bx + 0.180, 0.190, 0.265),
    ]
    _add_tube("ChromeSteamWand", wand_pts, 0.009, 18, chrome)
    _add_lathe("SteamWandGripSleeve", [
        (0.0, -0.058), (0.015, -0.058), (0.015, 0.058), (0.0, 0.058),
    ], 20, gunmetal, loc=(bx + 0.068, 0.208, 0.515), rot=(0.10, 0.32, 0.0))
    _add_lathe("SteamTipNozzle", [
        (0.0, -0.018), (0.015, -0.018), (0.012, 0.008), (0.007, 0.016), (0.0, 0.016),
    ], 18, brass, loc=(bx + 0.182, 0.188, 0.258), rot=(0.2, -0.4, 0.0))

    # 7. Sight glass on -Y side of boiler
    sg_y = -0.172
    _add_lathe("SightElbow_Bot", [(0.0, -0.024), (0.018, -0.024), (0.018, 0.024), (0.0, 0.024)], 18, brass, loc=(bx, sg_y + 0.015, 0.240), rot=(math.pi * 0.5, 0.0, 0.0))
    _add_lathe("SightElbow_Top", [(0.0, -0.024), (0.018, -0.024), (0.018, 0.024), (0.0, 0.024)], 18, brass, loc=(bx, sg_y + 0.015, 0.550), rot=(math.pi * 0.5, 0.0, 0.0))
    _add_lathe("SightHexNut_Bot", [(0.0, -0.020), (0.022, -0.020), (0.022, 0.020), (0.0, 0.020)], 6, brass, loc=(bx, sg_y, 0.258))
    _add_lathe("SightHexNut_Top", [(0.0, -0.020), (0.022, -0.020), (0.022, 0.020), (0.0, 0.020)], 6, brass, loc=(bx, sg_y, 0.532))
    _add_lathe("SightGlassTube", [(0.0, -0.142), (0.013, -0.142), (0.013, 0.142), (0.0, 0.142)], 16, sight_glass, loc=(bx, sg_y, 0.395))
    for rx in (-0.019, 0.019):
        _add_lathe(f"SightGuardRod_{rx:+.3f}", [(0.0, -0.145), (0.004, -0.145), (0.004, 0.145), (0.0, 0.145)], 10, chrome, loc=(bx + rx, sg_y, 0.395))

    # 8. Slatted drip tray + power toggle switch
    _add_bevel_box("DripTrayBezel", (0.246, 0.284, 0.022), loc=(0.155, 0.0, 0.146), bevel=0.005, segs=2, mat=chrome)
    _add_bevel_box("DripTrayBasinDark", (0.216, 0.252, 0.014), loc=(0.155, 0.0, 0.154), bevel=0.002, segs=1, mat=gunmetal)
    for k in range(9):
        sy = -0.104 + k * 0.026
        _add_bevel_box(f"DripGrilleSlat_{k}", (0.222, 0.014, 0.012), loc=(0.155, sy, 0.162), bevel=0.003, segs=2, mat=chrome)

    _add_bevel_box("PowerSwitchHousing", (0.030, 0.054, 0.042), loc=(-0.345, -0.055, 0.105), bevel=0.004, segs=2, mat=gunmetal)
    _add_lathe("BrassToggleGuard", [(0.0, -0.008), (0.014, -0.008), (0.014, 0.008), (0.0, 0.008)], 18, brass, loc=(-0.362, -0.055, 0.105), rot=(0.0, math.pi * 0.5, 0.0))
    _add_lathe("ToggleLever", [(0.0, -0.014), (0.007, -0.014), (0.005, 0.014), (0.0, 0.014)], 14, chrome, loc=(-0.372, -0.055, 0.105), rot=(0.0, math.pi * 0.38, 0.0))

    _ground_scene()
