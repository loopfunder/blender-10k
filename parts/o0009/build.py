"""Deterministic Blender 5.3.0 builder for o0009: Ceramic Teapot with Bamboo Handle."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=12.0,
                  grain_amp=0.08, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.6, coat=0.0, coat_rough=0.14, tex_sz=128, speckle=0.0):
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
            n2 = noise.noise(p * 3.1)
            val = 0.65 * n1 + 0.35 * n2
            sp_dark = 1.0
            if speckle > 0.0:
                sp = noise.noise(Vector((u * 42.0 + seed_off, v * 42.0, seed_off)))
                if sp > 0.56:
                    sp_dark = 1.0 - speckle
            h_grid[y][x] = val
            idx = (y * tex_sz + x) * 4
            shade = (1.0 + val * grain_amp * 2.0) * sp_dark
            alb_px[idx] = max(0.0, min(1.0, base_rgb[0] * shade))
            alb_px[idx + 1] = max(0.0, min(1.0, base_rgb[1] * shade))
            alb_px[idx + 2] = max(0.0, min(1.0, base_rgb[2] * shade))
            alb_px[idx + 3] = 1.0

            r_val = max(0.04, min(0.98, roughness + val * 0.09))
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


def _add_tube(name, points, radii, segs, mat, closed=False, hollow_end=False):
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
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((c0, rings[0][sn], rings[0][s]))
        if hollow_end:
            t_end = (pts[-1] - pts[-2]).normalized()
            up = Vector((0.0, 0.0, 1.0)) if abs(t_end.z) < 0.92 else Vector((1.0, 0.0, 0.0))
            u = t_end.cross(up).normalized()
            v = t_end.cross(u).normalized()
            r_end = radii[-1] if isinstance(radii, (list, tuple)) else radii
            inner_r = r_end * 0.66
            inner_ring = [bm.verts.new(pts[-1] + (u * math.cos(2.0 * math.pi * s / segs) + v * math.sin(2.0 * math.pi * s / segs)) * inner_r) for s in range(segs)]
            deep_ring = [bm.verts.new(pts[-1] - t_end * 0.025 + (u * math.cos(2.0 * math.pi * s / segs) + v * math.sin(2.0 * math.pi * s / segs)) * (inner_r * 0.86)) for s in range(segs)]
            c1 = bm.verts.new(pts[-1] - t_end * 0.026)
            for s in range(segs):
                sn = (s + 1) % segs
                bm.faces.new((rings[-1][s], rings[-1][sn], inner_ring[sn], inner_ring[s]))
                bm.faces.new((inner_ring[s], inner_ring[sn], deep_ring[sn], deep_ring[s]))
                bm.faces.new((deep_ring[s], deep_ring[sn], c1))
        else:
            c1 = bm.verts.new(pts[-1])
            for s in range(segs):
                sn = (s + 1) % segs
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
    celadon = _pbr_textures(
        "CeladonCharcoalGlaze", (0.24, 0.36, 0.31), roughness=0.22, metallic=0.02,
        grain_scale=12.0, grain_amp=0.10, streak_x=3.5, streak_y=1.0,
        normal_strength=0.65, coat=0.62, coat_rough=0.12, tex_sz=128, speckle=0.45,
    )
    clay = _pbr_textures(
        "RawToastedClay", (0.44, 0.28, 0.18), roughness=0.78, metallic=0.0,
        grain_scale=22.0, grain_amp=0.12, normal_strength=0.75, tex_sz=96, speckle=0.20,
    )
    bamboo = _pbr_textures(
        "NaturalRoastedBamboo", (0.58, 0.42, 0.20), roughness=0.38, metallic=0.0,
        grain_scale=14.0, grain_amp=0.12, streak_x=4.0, streak_y=0.8,
        normal_strength=0.50, coat=0.28, coat_rough=0.18, tex_sz=96,
    )
    rattan = _pbr_textures(
        "DarkRattanBinding", (0.22, 0.13, 0.08), roughness=0.64, metallic=0.0,
        grain_scale=24.0, grain_amp=0.14, streak_x=4.0, streak_y=1.0,
        normal_strength=0.70, tex_sz=96,
    )
    brass = _pbr_textures(
        "AgedBrushedBrass", (0.76, 0.58, 0.22), roughness=0.28, metallic=0.90,
        grain_scale=18.0, grain_amp=0.08, normal_strength=0.45, coat=0.25, coat_rough=0.18, tex_sz=96,
    )

    # 1. Raw clay foot ring at Z = 0
    _add_lathe("RawClayFootRing", [
        (0.0, 0.0), (0.184, 0.0), (0.194, 0.022), (0.188, 0.044), (0.155, 0.044), (0.0, 0.032),
    ], 44, clay)

    # 2. Wheel-thrown celadon stoneware body
    _add_lathe("TeapotStonewareBody", [
        (0.0, 0.026), (0.190, 0.026), (0.236, 0.068), (0.264, 0.135),
        (0.265, 0.205), (0.246, 0.275), (0.204, 0.340), (0.162, 0.378),
        (0.148, 0.396), (0.134, 0.394), (0.130, 0.365), (0.0, 0.350),
    ], 48, celadon)

    # 3. Inset lid dome + brass collar + clay finial knob + vent grommet
    _add_lathe("InsetLidDome", [
        (0.0, 0.370), (0.136, 0.370), (0.138, 0.388), (0.118, 0.410),
        (0.072, 0.425), (0.030, 0.431), (0.0, 0.431),
    ], 44, celadon)
    _add_lathe("LidBrassCollar", [
        (0.0, 0.428), (0.032, 0.428), (0.032, 0.439), (0.024, 0.442), (0.0, 0.442),
    ], 28, brass)
    _add_lathe("LidFinialKnob", [
        (0.0, 0.424), (0.022, 0.424), (0.020, 0.444), (0.041, 0.460),
        (0.040, 0.478), (0.024, 0.491), (0.0, 0.491),
    ], 32, clay)
    _add_lathe("LidVentGrommet", [
        (0.0, 0.416), (0.010, 0.416), (0.010, 0.427), (0.006, 0.429), (0.0, 0.429),
    ], 16, brass, loc=(-0.062, 0.0, 0.0))

    # 4. S-curved tapered stoneware pouring spout
    spout_pts = [
        (0.210, 0.0, 0.140), (0.275, 0.0, 0.165), (0.330, 0.0, 0.215),
        (0.375, 0.0, 0.285), (0.410, 0.0, 0.352), (0.434, 0.0, 0.386),
    ]
    spout_rads = [0.052, 0.044, 0.036, 0.030, 0.024, 0.020]
    _add_tube("PouringSpout", spout_pts, spout_rads, 24, celadon, hollow_end=True)

    # 5. Shoulder lugs, brass clevis brackets, rivets, rattan wrap, and segmented bamboo bail handle
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        _add_bevel_box(
            f"ShoulderLug_{side}", (0.072, 0.046, 0.068),
            loc=(-0.015, sgn * 0.156, 0.372), rot=(sgn * 0.18, 0.0, 0.0),
            bevel=0.012, segs=3, mat=celadon,
        )
        _add_bevel_box(
            f"BrassClevis_{side}", (0.036, 0.048, 0.088),
            loc=(-0.015, sgn * 0.174, 0.412), bevel=0.006, segs=2, mat=brass,
        )
        for r_idx, x_off in ((1, 0.002), (2, -0.032)):
            _add_lathe(f"BrassRivet_{side}{r_idx}", [
                (0.0, -0.006), (0.006, -0.006), (0.006, 0.006), (0.0, 0.006),
            ], 14, brass, loc=(x_off, sgn * 0.182, 0.434), rot=(0.0, math.pi * 0.5, 0.0))

        # Rattan wrap sleeve around lower bamboo ends
        wrap_pts = [
            (-0.015, sgn * 0.182, 0.452),
            (-0.015, sgn * 0.184, 0.480),
            (-0.015, sgn * 0.182, 0.508),
        ]
        _add_tube(f"RattanWrap_{side}", wrap_pts, 0.016, 18, rattan)

    # Segmented bamboo bail arch with natural bamboo nodes
    bail_pts = []
    bail_rads = []
    n_bail = 33
    for i in range(n_bail):
        t = i / (n_bail - 1)
        ang = -0.52 * math.pi + 1.04 * math.pi * t
        y = 0.182 * math.sin(ang)
        z = 0.480 + 0.170 * max(0.0, math.cos(ang)) ** 0.85
        if i <= 3 or i >= n_bail - 4:
            z = 0.405 + (0.075 * (i / 3.0 if i <= 3 else (n_bail - 1 - i) / 3.0))
        x = -0.015
        # Bamboo internode ridges at 4 positions
        bump = 0.0
        for node_t in (0.22, 0.41, 0.59, 0.78):
            d = abs(t - node_t)
            if d < 0.035:
                bump = max(bump, 0.0035 * (1.0 - d / 0.035))
        bail_pts.append((x, y, z))
        bail_rads.append(0.014 + bump)
    _add_tube("BambooBailHandle", bail_pts, bail_rads, 20, bamboo)

    _ground_scene()
