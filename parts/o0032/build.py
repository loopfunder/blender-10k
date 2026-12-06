"""Deterministic Blender 5.3.0 builder for o0032: Brass Refracting Telescope on Tripod."""

import math
import bmesh
import bpy
from mathutils import Euler, Matrix, Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=12.0,
                  grain_amp=0.06, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.45, coat=0.0, coat_rough=0.14, tex_sz=96):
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
                 uv_scale=2.5, smooth=True):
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
    segs = max(segs, int(round(segs * 1.5)))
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


def _add_bevel_box(name, size, loc, rot=(0.0, 0.0, 0.0), bevel=0.004, segs=2, mat=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs, affect="EDGES", clamp_overlap=True)
    return _finish_mesh(bm, name, mat, loc=loc, rot=rot)


def _add_strut(name, p0, p1, w, d, mat, bevel=0.004):
    v0 = Vector(p0)
    v1 = Vector(p1)
    mid = (v0 + v1) * 0.5
    vec = v1 - v0
    length = vec.length
    quat = vec.normalized().to_track_quat("Z", "Y")
    return _add_bevel_box(name, (w, d, length), loc=mid, rot=quat.to_euler(), bevel=bevel, segs=2, mat=mat)


def _ground_scene():
    bpy.context.view_layer.update()
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    min_z = min((o.matrix_world @ Vector(c)).z for o in objs for c in o.bound_box)
    for o in objs:
        o.location.z -= min_z
    bpy.context.view_layer.update()


def build():
    brass = _pbr_textures(
        "PolishedBrass", (0.86, 0.68, 0.24), roughness=0.18, metallic=0.94,
        grain_scale=16.0, grain_amp=0.06, streak_x=2.8, streak_y=0.6,
        normal_strength=0.38, coat=0.40, coat_rough=0.10, tex_sz=96,
    )
    aged_brass = _pbr_textures(
        "AgedBrassTrim", (0.68, 0.52, 0.20), roughness=0.28, metallic=0.88,
        grain_scale=18.0, grain_amp=0.08, normal_strength=0.48, coat=0.25, coat_rough=0.18, tex_sz=96,
    )
    mahogany = _pbr_textures(
        "OiledMahogany", (0.34, 0.11, 0.055), roughness=0.30, metallic=0.0,
        grain_scale=9.0, grain_amp=0.18, streak_x=5.0, streak_y=0.8,
        normal_strength=0.52, coat=0.45, coat_rough=0.14, tex_sz=128,
    )
    chrome = _pbr_textures(
        "DrawtubeChrome", (0.86, 0.88, 0.90), roughness=0.10, metallic=0.97,
        grain_scale=20.0, grain_amp=0.04, normal_strength=0.25, coat=0.40, coat_rough=0.08, tex_sz=64,
    )
    gunmetal = _pbr_textures(
        "BluedGunmetal", (0.12, 0.15, 0.19), roughness=0.32, metallic=0.85,
        grain_scale=18.0, grain_amp=0.08, normal_strength=0.45, coat=0.25, coat_rough=0.16, tex_sz=96,
    )
    baffle = _pbr_textures(
        "OpticalBaffleBlack", (0.03, 0.032, 0.036), roughness=0.84, metallic=0.0,
        grain_scale=24.0, grain_amp=0.08, normal_strength=0.45, tex_sz=64,
    )
    glass = _pbr_textures(
        "OpticalLensGlass", (0.14, 0.28, 0.38), roughness=0.06, metallic=0.12,
        grain_scale=8.0, grain_amp=0.04, normal_strength=0.15, coat=0.85, coat_rough=0.04, tex_sz=64,
    )

    # 1. Splayed 3-leg mahogany tripod with upper twin rails, lower leg, clamps, spreaders, accessory tray & rubber feet
    crown_z = 0.945
    foot_r = 0.430
    spread_z = 0.440
    spread_r = 0.195

    _add_lathe("TripodCrownHead", [
        (0.0, 0.895), (0.125, 0.895), (0.132, 0.945), (0.118, 0.995), (0.085, 1.012), (0.0, 1.012),
    ], 36, aged_brass)

    for k in range(3):
        ang = k * (2.0 * math.pi / 3.0) + math.radians(20.0)
        ca, sa = math.cos(ang), math.sin(ang)
        tx, ty = -sa, ca  # tangent vector

        # Hinge clevis ears & bolt
        for side, sgn in (("L", -1.0), ("R", 1.0)):
            _add_bevel_box(
                f"CrownClevisEar_{k}_{side}", (0.036, 0.016, 0.054),
                loc=(0.118 * ca + sgn * 0.030 * tx, 0.118 * sa + sgn * 0.030 * ty, 0.938),
                rot=(0.0, 0.0, ang), bevel=0.003, segs=2, mat=gunmetal,
            )
        _add_lathe(f"CrownHingeBolt_{k}", [
            (0.0, -0.064), (0.010, -0.064), (0.010, 0.064), (0.0, 0.064),
        ], 14, aged_brass, loc=(0.118 * ca, 0.118 * sa, 0.938), rot=(math.pi * 0.5, 0.0, ang))

        top_pt = Vector((0.118 * ca, 0.118 * sa, 0.938))
        foot_pt = Vector((foot_r * ca, foot_r * sa, 0.015))
        mid_pt = top_pt.lerp(foot_pt, 0.48)
        ferr_pt = top_pt.lerp(foot_pt, 0.95)

        # Twin upper rails
        for side, sgn in (("L", -1.0), ("R", 1.0)):
            off = Vector((sgn * 0.024 * tx, sgn * 0.024 * ty, 0.0))
            _add_strut(f"TripodUpperRail_{k}_{side}", top_pt + off, mid_pt + off, 0.024, 0.026, mahogany, bevel=0.003)

        # Lower leg + clamp collar + stem + thumbwheel + brass ferrule + rubber foot
        _add_strut(f"TripodLowerLeg_{k}", top_pt.lerp(foot_pt, 0.36), ferr_pt, 0.030, 0.030, mahogany, bevel=0.004)
        _add_bevel_box(
            f"LegClampCollar_{k}", (0.044, 0.078, 0.056),
            loc=mid_pt, rot=(0.0, 0.0, ang), bevel=0.004, segs=2, mat=aged_brass,
        )
        _add_lathe(f"LegClampStem_{k}", [
            (0.0, -0.021), (0.008, -0.021), (0.008, 0.021), (0.0, 0.021),
        ], 12, gunmetal, loc=mid_pt + Vector((0.028 * ca, 0.028 * sa, 0.0)), rot=(0.0, math.pi * 0.5, ang))
        _add_lathe(f"LegClampThumbwheel_{k}", [
            (0.0, -0.008), (0.022, -0.008), (0.022, 0.008), (0.0, 0.008),
        ], 20, brass, loc=mid_pt + Vector((0.045 * ca, 0.045 * sa, 0.0)), rot=(0.0, math.pi * 0.5, ang))

        _add_strut(f"BrassFootFerrule_{k}", ferr_pt + Vector((0.0, 0.0, 0.04)), foot_pt, 0.042, 0.042, aged_brass, bevel=0.008)
        _add_lathe(f"TripodRubberFoot_{k}", [
            (0.0, 0.0), (0.024, 0.0), (0.026, 0.015), (0.020, 0.030), (0.0, 0.030),
        ], 18, baffle, loc=(foot_r * ca, foot_r * sa, 0.0))

        # Spreader arm connecting leg to central accessory tray
        leg_sp = top_pt.lerp(foot_pt, 0.54)
        _add_strut(f"SpreaderArm_{k}", (0.125 * ca, 0.125 * sa, spread_z), leg_sp, 0.014, 0.020, gunmetal, bevel=0.002)
        _add_lathe(f"SpreaderPin_{k}", [
            (0.0, -0.013), (0.008, -0.013), (0.008, 0.013), (0.0, 0.013),
        ], 14, brass, loc=(leg_sp.x, leg_sp.y, leg_sp.z))

    # Central accessory tray + brass rim + finial + 2 spare eyepieces
    _add_lathe("AccessoryTrayMahogany", [
        (0.0, 0.422), (0.145, 0.422), (0.152, 0.438), (0.148, 0.454), (0.0, 0.450),
    ], 36, mahogany)
    _add_lathe("AccessoryTrayBrassRim", [
        (0.145, 0.426), (0.158, 0.426), (0.160, 0.444), (0.152, 0.456), (0.142, 0.454), (0.145, 0.426),
    ], 36, aged_brass)
    _add_lathe("AccessoryTrayCenterFinial", [
        (0.0, 0.385), (0.026, 0.385), (0.024, 0.445), (0.018, 0.460), (0.0, 0.464),
    ], 24, brass)
    for ep_x, h_top in ((-0.070, 0.492), (0.070, 0.508)):
        _add_lathe(f"SpareEyepiece_{ep_x:+.2f}", [
            (0.0, 0.442), (0.022, 0.442), (0.022, h_top - 0.012), (0.016, h_top), (0.0, h_top),
        ], 20, brass, loc=(ep_x, 0.0, 0.0))
        _add_lathe(f"SpareEyepieceGlass_{ep_x:+.2f}", [
            (0.0, -0.003), (0.012, -0.003), (0.012, 0.003), (0.0, 0.003),
        ], 14, glass, loc=(ep_x, 0.0, h_top))

    # 2. Azimuth collar, setting circle, lock wheel & alt-azimuth yoke fork
    _add_lathe("AzimuthSettingCircle", [
        (0.0, 1.006), (0.086, 1.006), (0.086, 1.062), (0.076, 1.126), (0.0, 1.126),
    ], 36, gunmetal)
    _add_lathe("AzimuthBrassCollar", [
        (0.0, 1.055), (0.092, 1.055), (0.092, 1.088), (0.0, 1.088),
    ], 32, brass)
    _add_lathe("AzimuthLockStem", [(0.0, -0.030), (0.008, -0.030), (0.008, 0.030), (0.0, 0.030)], 14, aged_brass, loc=(0.085, 0.0, 1.045), rot=(0.0, math.pi * 0.5, 0.0))
    _add_lathe("AzimuthLockWheel", [(0.0, -0.008), (0.026, -0.008), (0.026, 0.008), (0.0, 0.008)], 24, brass, loc=(0.112, 0.0, 1.045), rot=(0.0, math.pi * 0.5, 0.0))

    _add_bevel_box("YokeBaseBridge", (0.072, 0.252, 0.042), loc=(0.0, 0.0, 1.132), bevel=0.005, segs=2, mat=gunmetal)
    pivot_z = 1.240
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        _add_bevel_box(f"YokeForkArm_{side}", (0.052, 0.026, 0.144), loc=(0.0, sgn * 0.114, 1.195), bevel=0.004, segs=2, mat=gunmetal)
        _add_lathe(f"TrunnionBearing_{side}", [(0.0, -0.019), (0.032, -0.019), (0.032, 0.019), (0.0, 0.019)], 24, aged_brass, loc=(0.0, sgn * 0.114, pivot_z), rot=(math.pi * 0.5, 0.0, 0.0))
        _add_lathe(f"TrunnionAxle_{side}", [(0.0, -0.040), (0.012, -0.040), (0.012, 0.040), (0.0, 0.040)], 16, gunmetal, loc=(0.0, sgn * 0.105, pivot_z), rot=(math.pi * 0.5, 0.0, 0.0))
        _add_lathe(f"AltitudeTensionWheel_{side}", [(0.0, -0.010), (0.036, -0.010), (0.036, 0.010), (0.0, 0.010)], 28, brass, loc=(0.0, sgn * 0.145, pivot_z), rot=(math.pi * 0.5, 0.0, 0.0))

    # Altitude slow-motion rod + turnbuckle connecting yoke bridge to OTA
    _add_bevel_box("AltBraceBotLug", (0.026, 0.026, 0.026), loc=(-0.055, 0.0, 1.148), bevel=0.003, segs=2, mat=aged_brass)
    _add_bevel_box("AltBraceTopLug", (0.026, 0.026, 0.028), loc=(-0.145, 0.0, 1.255), bevel=0.003, segs=2, mat=aged_brass)
    _add_strut("AltSlowMotionRod", (-0.055, 0.0, 1.148), (-0.145, 0.0, 1.255), 0.014, 0.014, chrome, bevel=0.002)
    _add_lathe("AltTurnbuckleSleeve", [(0.0, -0.034), (0.016, -0.034), (0.016, 0.034), (0.0, 0.034)], 20, brass, loc=(-0.100, 0.0, 1.201), rot=(0.0, -0.68, 0.0))

    # 3. Optical Tube Assembly (tilted 24 deg upward along +X)
    tilt = Euler((0.0, math.radians(66.0), 0.0), "XYZ").to_matrix()
    ota_origin = Vector((0.0, 0.0, pivot_z))

    def ota_xform(local_pt, extra_rot=(0.0, 0.0, 0.0)):
        w_loc = ota_origin + (tilt @ Vector(local_pt))
        m_rot = tilt @ Euler(extra_rot, "XYZ").to_matrix()
        return w_loc, m_rot.to_euler()

    # Cradle collar
    l_c, r_c = ota_xform((0.0, 0.0, 0.0))
    _add_lathe("OTACradleCollar", [(0.0, -0.065), (0.092, -0.065), (0.092, 0.065), (0.0, 0.065)], 36, aged_brass, loc=l_c, rot=r_c)

    # Main brass optical tube
    _add_lathe("MainBrassOpticalTube", [
        (0.0, -0.340), (0.072, -0.340), (0.088, -0.100), (0.096, 0.250), (0.096, 0.525), (0.0, 0.525),
    ], 40, brass, loc=l_c, rot=r_c)

    # Dew shield + interior baffle + objective glass
    _add_lathe("BrassDewShield", [
        (0.0, 0.505), (0.104, 0.505), (0.111, 0.530), (0.111, 0.764), (0.096, 0.764), (0.095, 0.535), (0.0, 0.535),
    ], 40, brass, loc=l_c, rot=r_c)
    _add_lathe("DewShieldInteriorBaffle", [
        (0.0, 0.538), (0.095, 0.538), (0.096, 0.745), (0.088, 0.745), (0.085, 0.550), (0.0, 0.550),
    ], 32, baffle, loc=l_c, rot=r_c)
    _add_lathe("ObjectiveLensGlass", [
        (0.0, 0.525), (0.088, 0.525), (0.091, 0.548), (0.078, 0.566), (0.0, 0.571),
    ], 32, glass, loc=l_c, rot=r_c)

    # Focuser tailpiece, drawtube, rack & pinion + dual handwheels
    _add_lathe("FocuserTailpiece", [
        (0.0, -0.490), (0.036, -0.490), (0.056, -0.420), (0.064, -0.328), (0.0, -0.328),
    ], 32, aged_brass, loc=l_c, rot=r_c)
    _add_lathe("FocuserDrawtube", [
        (0.0, -0.600), (0.031, -0.600), (0.031, -0.480), (0.0, -0.480),
    ], 28, chrome, loc=l_c, rot=r_c)

    l_rp, r_rp = ota_xform((0.0, 0.0, -0.455))
    _add_bevel_box("RackPinionHousing", (0.036, 0.068, 0.062), loc=l_rp, rot=r_rp, bevel=0.004, segs=2, mat=gunmetal)
    _add_bevel_box("FocuserRackBar", (0.012, 0.014, 0.140), loc=ota_xform((-0.030, 0.0, -0.520))[0], rot=r_rp, bevel=0.002, segs=1, mat=aged_brass)
    l_ps, r_ps = ota_xform((0.0, 0.0, -0.455), extra_rot=(math.pi * 0.5, 0.0, 0.0))
    _add_lathe("FocuserPinionShaft", [(0.0, -0.092), (0.008, -0.092), (0.008, 0.092), (0.0, 0.092)], 16, chrome, loc=l_ps, rot=r_ps)
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        l_hw, r_hw = ota_xform((0.0, sgn * 0.088, -0.455), extra_rot=(math.pi * 0.5, 0.0, 0.0))
        _add_lathe(f"FocuserHandwheel_{side}", [(0.0, -0.009), (0.040, -0.009), (0.040, 0.009), (0.0, 0.009)], 28, brass, loc=l_hw, rot=r_hw)

    # Star diagonal & eyepiece
    l_sd, r_sd = ota_xform((0.0, 0.0, -0.615))
    _add_bevel_box("StarDiagonalBody", (0.068, 0.056, 0.068), loc=l_sd, rot=r_sd, bevel=0.006, segs=2, mat=gunmetal)
    _add_bevel_box("StarDiagonalBackPlate", (0.014, 0.048, 0.056), loc=ota_xform((0.0, 0.0, -0.648))[0], rot=r_sd, bevel=0.003, segs=1, mat=aged_brass)
    l_ep, r_ep = ota_xform((-0.025, 0.0, -0.615), extra_rot=(0.0, -math.pi * 0.5, 0.0))
    _add_lathe("EyepieceBrassBarrel", [(0.0, -0.020), (0.029, -0.020), (0.029, 0.116), (0.0, 0.116)], 28, brass, loc=l_ep, rot=r_ep)
    _add_lathe("EyepieceRubberCup", [(0.0, 0.110), (0.026, 0.110), (0.031, 0.142), (0.020, 0.142), (0.0, 0.125)], 24, baffle, loc=l_ep, rot=r_ep)
    _add_lathe("EyepieceOcularLens", [(0.0, -0.003), (0.016, -0.003), (0.016, 0.003), (0.0, 0.003)], 16, glass, loc=ota_xform((-0.142, 0.0, -0.615))[0], rot=r_ep)

    # 4. Collimated finder scope mounted above OTA (-X in local OTA frame = upward)
    f_x = -0.142
    for f_idx, fz in enumerate((-0.12, 0.10)):
        _add_bevel_box(f"FinderFoot_{f_idx}", (0.028, 0.034, 0.032), loc=ota_xform((-0.095, 0.0, fz))[0], rot=r_c, bevel=0.003, segs=1, mat=aged_brass)
        _add_bevel_box(f"FinderStanchion_{f_idx}", (0.042, 0.018, 0.016), loc=ota_xform((-0.118, 0.0, fz))[0], rot=r_c, bevel=0.002, segs=1, mat=gunmetal)
        _add_lathe(f"FinderRing_{f_idx}", [(0.026, -0.014), (0.038, -0.014), (0.038, 0.014), (0.026, 0.014), (0.026, -0.014)], 24, aged_brass, loc=ota_xform((f_x, 0.0, fz))[0], rot=r_c)
        for ang_deg in (30, 150, 270):
            ra = math.radians(ang_deg)
            lx = f_x + 0.038 * math.cos(ra)
            ly = 0.038 * math.sin(ra)
            l_sc, r_sc = ota_xform((lx, ly, fz), extra_rot=(0.0, math.pi * 0.5, ra))
            _add_lathe(f"FinderCollimScrew_{f_idx}_{ang_deg}", [(0.0, -0.011), (0.005, -0.011), (0.005, 0.011), (0.0, 0.011)], 10, brass, loc=l_sc, rot=r_sc)

    l_ft, r_ft = ota_xform((f_x, 0.0, 0.0))
    _add_lathe("FinderScopeTube", [
        (0.0, -0.340), (0.022, -0.340), (0.020, -0.220), (0.026, -0.180),
        (0.028, 0.140), (0.033, 0.252), (0.0, 0.252),
    ], 28, brass, loc=l_ft, rot=r_ft)
    _add_lathe("FinderObjectiveGlass", [(0.0, -0.004), (0.026, -0.004), (0.026, 0.004), (0.0, 0.004)], 18, glass, loc=ota_xform((f_x, 0.0, 0.252))[0], rot=r_c)

    _ground_scene()
