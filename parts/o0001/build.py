"""Deterministic Blender 5.3.0 builder for o0001: Espresso Moka Pot."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=14.0,
                  grain_amp=0.06, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.40, coat=0.0, coat_rough=0.15, tex_sz=96):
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


def _finish_mesh(bm, name, mat, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), uv_scale=2.6, smooth=True):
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


def _add_lathe(name, profile, segs, mat, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), smooth=True):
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
    return _finish_mesh(bm, name, mat, loc=loc, rot=rot, smooth=smooth)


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


def _ground_scene():
    bpy.context.view_layer.update()
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    min_z = min((o.matrix_world @ Vector(c)).z for o in objs for c in o.bound_box)
    for o in objs:
        o.location.z -= min_z
    bpy.context.view_layer.update()


def build():
    alu = _pbr_textures(
        "BrushedAluminum", (0.76, 0.78, 0.80), roughness=0.24, metallic=0.92,
        grain_scale=18.0, grain_amp=0.07, streak_x=3.0, streak_y=0.6,
        normal_strength=0.40, coat=0.25, coat_rough=0.14, tex_sz=96,
    )
    bakelite = _pbr_textures(
        "BakeliteBlack", (0.06, 0.06, 0.068), roughness=0.30, metallic=0.04,
        grain_scale=14.0, grain_amp=0.06, normal_strength=0.35, coat=0.42, coat_rough=0.16, tex_sz=96,
    )
    brass = _pbr_textures(
        "BrassValve", (0.84, 0.65, 0.24), roughness=0.22, metallic=0.94,
        grain_scale=16.0, grain_amp=0.06, normal_strength=0.40, coat=0.30, coat_rough=0.15, tex_sz=96,
    )
    gasket = _pbr_textures(
        "SiliconeWaistSeal", (0.28, 0.14, 0.08), roughness=0.65, metallic=0.0,
        grain_scale=20.0, grain_amp=0.08, normal_strength=0.45, tex_sz=64,
    )

    # 1. Octagonal lower boiler & upper collector chamber (beveled 8-panel Moka facets)
    _add_lathe("MokaLowerBoiler", [
        (0.0, 0.0), (0.210, 0.0), (0.222, 0.025), (0.215, 0.060),
        (0.185, 0.190), (0.165, 0.295), (0.142, 0.320), (0.0, 0.320),
    ], 16, alu, smooth=False)
    _add_lathe("MokaUpperPot", [
        (0.0, 0.338), (0.140, 0.338), (0.155, 0.440), (0.175, 0.580),
        (0.194, 0.720), (0.198, 0.750), (0.162, 0.750), (0.150, 0.640), (0.0, 0.640),
    ], 16, alu, smooth=False)

    # 2. Knurled decorative waist ring & silicone seal
    _add_lathe("WaistSealRing", [
        (0.0, 0.312), (0.158, 0.312), (0.158, 0.346), (0.0, 0.346),
    ], 64, gasket)
    _add_lathe("WaistCollar", [
        (0.142, 0.315), (0.168, 0.320), (0.168, 0.342), (0.142, 0.347),
    ], 64, alu)

    # 3. Domed octagonal lid + hinge barrel + turned Bakelite finial knob
    _add_lathe("MokaLid", [
        (0.0, 0.740), (0.192, 0.740), (0.182, 0.785), (0.115, 0.840), (0.042, 0.862), (0.0, 0.862),
    ], 16, alu, smooth=False)
    _add_lathe("LidHingePin", [
        (0.0, -0.045), (0.014, -0.045), (0.014, 0.045), (0.0, 0.045),
    ], 32, alu, loc=(-0.185, 0.0, 0.742), rot=(math.pi * 0.5, 0.0, 0.0))
    _add_lathe("MokaKnob", [
        (0.0, 0.840), (0.026, 0.840), (0.022, 0.888), (0.048, 0.930),
        (0.044, 0.962), (0.020, 0.974), (0.0, 0.974),
    ], 64, bakelite)

    # 4. Pouring spout integrated on +X side
    _add_tube("MokaSpout", [
        (0.130, 0.0, 0.595), (0.160, 0.0, 0.625), (0.190, 0.0, 0.658),
        (0.220, 0.0, 0.695), (0.248, 0.0, 0.730), (0.272, 0.0, 0.755),
    ], [0.046, 0.043, 0.039, 0.033, 0.025, 0.018], 48, alu)

    # 5. Swept ergonomic Bakelite handle
    handle_pts = [
        (-0.135, 0.0, 0.680), (-0.175, 0.0, 0.694), (-0.215, 0.0, 0.702), (-0.255, 0.0, 0.700),
        (-0.292, 0.0, 0.688), (-0.320, 0.0, 0.658), (-0.338, 0.0, 0.618), (-0.346, 0.0, 0.570),
        (-0.346, 0.0, 0.515), (-0.340, 0.0, 0.460), (-0.322, 0.0, 0.415), (-0.290, 0.0, 0.376),
        (-0.248, 0.0, 0.358), (-0.195, 0.0, 0.375), (-0.135, 0.0, 0.398),
    ]
    handle_rads = [0.024, 0.0245, 0.025, 0.0255, 0.026, 0.027, 0.028, 0.0275, 0.027, 0.026, 0.025, 0.024, 0.0225, 0.022, 0.022]
    _add_tube("MokaHandle", handle_pts, handle_rads, 48, bakelite)

    # 6. Brass safety pressure valve on lower boiler + handle pin
    _add_lathe("SafetyValve", [
        (0.0, -0.020), (0.028, -0.020), (0.028, 0.010), (0.025, 0.026),
        (0.020, 0.042), (0.010, 0.046), (0.0, 0.046),
    ], 40, brass, loc=(0.175, 0.0, 0.210), rot=(0.0, math.pi * 0.5, 0.0))
    _add_lathe("HandlePivotRivet", [
        (0.0, -0.028), (0.010, -0.028), (0.010, 0.028), (0.0, 0.028),
    ], 24, brass, loc=(-0.180, 0.0, 0.692), rot=(math.pi * 0.5, 0.0, 0.0))

    _ground_scene()
