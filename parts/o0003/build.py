"""Deterministic Blender 5.3.0 builder for o0003: Twin-Lens Reflex Camera."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=16.0,
                  grain_amp=0.08, streak_x=1.0, streak_y=1.0,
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


def _finish_mesh(bm, name, mat, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), uv_scale=2.8, smooth=True):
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


def _add_bevel_box(name, size, loc, rot=(0.0, 0.0, 0.0), bevel=0.015, segs=4, mat=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs, affect="EDGES", clamp_overlap=True)
    return _finish_mesh(bm, name, mat, loc=loc, rot=rot)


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
    leather = _pbr_textures(
        "PebbleLeather", (0.08, 0.08, 0.09), roughness=0.68, metallic=0.04,
        grain_scale=28.0, grain_amp=0.14, normal_strength=0.75, coat=0.15, coat_rough=0.28, tex_sz=128,
    )
    chrome = _pbr_textures(
        "SatinChrome", (0.82, 0.84, 0.86), roughness=0.18, metallic=0.95,
        grain_scale=18.0, grain_amp=0.05, streak_x=2.8, streak_y=0.6,
        normal_strength=0.30, coat=0.35, coat_rough=0.10, tex_sz=96,
    )
    glass = _pbr_textures(
        "CoatedLensGlass", (0.10, 0.22, 0.36), roughness=0.06, metallic=0.15,
        grain_scale=8.0, grain_amp=0.04, normal_strength=0.15, coat=0.85, coat_rough=0.04, tex_sz=64,
    )
    brass = _pbr_textures(
        "BrassDial", (0.82, 0.65, 0.24), roughness=0.24, metallic=0.92,
        grain_scale=16.0, grain_amp=0.07, normal_strength=0.40, coat=0.30, coat_rough=0.15, tex_sz=64,
    )

    _add_bevel_box("CameraBody", (0.28, 0.30, 0.52), loc=(0.0, 0.0, 0.29), bevel=0.05, segs=6, mat=leather)
    for sy in (-0.145, 0.145):
        _add_lathe(f"SideGrip_{sy:+.3f}", [(0.0, -0.25), (0.135, -0.25), (0.135, 0.25), (0.0, 0.25)], 36, leather, loc=(0.0, sy, 0.29))
    _add_lathe("BottomBaseRing", [(0.0, 0.0), (0.23, 0.0), (0.24, 0.025), (0.22, 0.045), (0.0, 0.045)], 44, chrome)
    _add_lathe("TopCrownRing", [(0.0, 0.535), (0.22, 0.535), (0.23, 0.56), (0.20, 0.58), (0.0, 0.58)], 44, chrome)
    _add_bevel_box("FrontLensPlate", (0.04, 0.28, 0.42), loc=(0.14, 0.0, 0.29), bevel=0.015, segs=4, mat=chrome)

    for idx, z_pos in enumerate((0.18, 0.39)):
        _add_lathe(f"LensBarrel_{idx}", [
            (0.0, -0.02), (0.105, -0.02), (0.105, 0.04), (0.092, 0.055),
            (0.096, 0.095), (0.082, 0.115), (0.070, 0.115), (0.064, 0.08), (0.0, 0.08),
        ], 56, chrome, loc=(0.14, 0.0, z_pos), rot=(0.0, math.pi * 0.5, 0.0))
        _add_sphere(f"LensGlass_{idx}", 0.068, 36, 20, loc=(0.232, 0.0, z_pos), scale=(0.45, 1.0, 1.0), mat=glass)

    _add_lathe("ViewfinderHood", [
        (0.19, 0.56), (0.19, 0.62), (0.15, 0.78), (0.135, 0.78), (0.17, 0.60), (0.0, 0.60),
    ], 4, leather, rot=(0.0, 0.0, math.pi * 0.25), smooth=False)
    _add_sphere("FinderLens", 0.11, 28, 16, loc=(0.0, 0.0, 0.59), scale=(1.0, 1.0, 0.2), mat=glass)
    _add_lathe("ShutterButton", [(0.0, 0.0), (0.024, 0.0), (0.024, 0.03), (0.016, 0.038), (0.0, 0.038)], 24, brass, loc=(0.155, -0.095, 0.085), rot=(0.0, math.pi * 0.5, 0.0))

    for side_y, z_pos, r, m in ((0.23, 0.20, 0.075, chrome), (0.23, 0.44, 0.058, brass), (-0.23, 0.28, 0.065, chrome)):
        sign = 1.0 if side_y > 0 else -1.0
        _add_lathe(f"Dial_{z_pos:.2f}_{int(sign)}", [
            (0.0, -0.02), (r, -0.02), (r, 0.045), (r * 0.82, 0.065), (0.0, 0.065),
        ], 36, m, loc=(0.0, side_y, z_pos), rot=(-sign * math.pi * 0.5, 0.0, 0.0))

    _ground_scene()
