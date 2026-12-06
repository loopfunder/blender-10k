"""Deterministic Blender 5.3.0 builder for o0010: Wooden Pepper Mill."""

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


def _finish_mesh(bm, name, mat, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), uv_scale=2.4, smooth=True):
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


def _add_lathe(name, profile, segs, mat, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), flute_amp=0.0, flute_n=0):
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        if r <= 1e-5:
            rings.append([bm.verts.new((0.0, 0.0, z))])
        else:
            ring = []
            for s in range(segs):
                a = 2.0 * math.pi * s / segs
                rr = r + (flute_amp * math.cos(flute_n * a) if flute_n > 0 else 0.0)
                ring.append(bm.verts.new((rr * math.cos(a), rr * math.sin(a), z)))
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


def _ground_scene():
    bpy.context.view_layer.update()
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    min_z = min((o.matrix_world @ Vector(c)).z for o in objs for c in o.bound_box)
    for o in objs:
        o.location.z -= min_z
    bpy.context.view_layer.update()


def build():
    walnut = _pbr_textures(
        "TurnedWalnut", (0.28, 0.14, 0.068), roughness=0.30, metallic=0.0,
        grain_scale=9.0, grain_amp=0.16, streak_x=4.5, streak_y=0.65,
        normal_strength=0.45, coat=0.42, coat_rough=0.14, tex_sz=64,
    )
    stainless = _pbr_textures(
        "BrushedStainless", (0.76, 0.78, 0.80), roughness=0.22, metallic=0.94,
        grain_scale=18.0, grain_amp=0.06, streak_x=3.5, streak_y=0.6,
        normal_strength=0.35, coat=0.25, coat_rough=0.12, tex_sz=64,
    )
    brass = _pbr_textures(
        "KnurledBrass", (0.85, 0.66, 0.24), roughness=0.24, metallic=0.92,
        grain_scale=22.0, grain_amp=0.08, normal_strength=0.45, coat=0.30, coat_rough=0.14, tex_sz=64,
    )

    _add_lathe("BurrBaseRing", [
        (0.0, 0.0), (0.112, 0.0), (0.118, 0.015), (0.118, 0.032), (0.0, 0.032),
    ], 48, stainless)

    _add_lathe("MillBaseFoot", [
        (0.0, 0.008), (0.148, 0.008), (0.160, 0.025), (0.162, 0.060),
        (0.150, 0.095), (0.125, 0.122), (0.132, 0.142), (0.126, 0.156), (0.0, 0.156),
    ], 56, walnut)

    body_profile = [(0.0, 0.145), (0.124, 0.145)]
    for i in range(17):
        t = i / 16.0
        z = 0.155 + t * 0.465
        waist = math.sin(t * math.pi)
        r = 0.124 - 0.044 * waist + 0.010 * math.sin(t * math.pi * 2.0) * 0.25
        body_profile.append((r, z))
    body_profile.extend([(0.126, 0.625), (0.116, 0.635), (0.0, 0.635)])
    _add_lathe("MillWaistedBody", body_profile, 56, walnut)

    _add_lathe("StainlessWaistRing", [
        (0.0, 0.618), (0.130, 0.618), (0.134, 0.626), (0.134, 0.654),
        (0.130, 0.662), (0.0, 0.662),
    ], 56, stainless)

    head_profile = [(0.0, 0.652), (0.122, 0.652), (0.132, 0.675)]
    for i in range(11):
        t = i / 10.0
        ang = t * math.pi * 0.48
        r = 0.132 * math.cos(ang) * 0.96 + 0.018
        z = 0.695 + 0.180 * math.sin(ang)
        head_profile.append((r, z))
    head_profile.extend([(0.046, 0.885), (0.0, 0.885)])
    _add_lathe("MillRotatingHead", head_profile, 56, walnut)

    _add_lathe("BrassShaftCollar", [
        (0.0, 0.876), (0.056, 0.876), (0.058, 0.896), (0.048, 0.918), (0.0, 0.918),
    ], 48, brass)

    _add_lathe("KnurledBrassFinial", [
        (0.0, 0.910), (0.036, 0.910), (0.046, 0.930), (0.048, 0.960),
        (0.042, 0.990), (0.026, 1.012), (0.0, 1.022),
    ], 64, brass, flute_amp=0.0032, flute_n=16)

    _ground_scene()
