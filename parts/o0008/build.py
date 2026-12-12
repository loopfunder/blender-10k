"""Deterministic Blender 5.3.0 builder for o0008: Gooseneck Pour-Over Kettle."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=12.0,
                  grain_amp=0.06, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.6, coat=0.0, coat_rough=0.15, tex_sz=128):
    # Match bump amplitude to the physical finish. The original seed and
    # colour recipe stay fixed when the texture sampling density changes.
    tex_sz = max(160, tex_sz)
    label = name.lower()
    organic = any(k in label for k in ('bark','cork','leather','moss','foliage','felt','paper','cane','stone'))
    polished = any(k in label for k in ('glass','chrome','mirror','polished','enamel','glaze','steel','brass','aluminum'))
    normal_strength *= .46 if organic else .056 if polished else .163
    grain_amp *= .82 if organic else .39 if polished else .73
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
                 uv_scale=2.4, smooth=True):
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
            inner_r = r_end * 0.68
            inner_ring = [bm.verts.new(pts[-1] + (u * math.cos(2.0 * math.pi * s / segs) + v * math.sin(2.0 * math.pi * s / segs)) * inner_r) for s in range(segs)]
            deep_ring = [bm.verts.new(pts[-1] - t_end * 0.025 + (u * math.cos(2.0 * math.pi * s / segs) + v * math.sin(2.0 * math.pi * s / segs)) * (inner_r * 0.88)) for s in range(segs)]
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


def _add_bevel_box(name, size, loc, rot=(0.0, 0.0, 0.0), bevel=0.005, segs=2, mat=None):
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


from math import pi, sin, cos, sqrt, floor, atan2, hypot
from mathutils import Vector as V, Matrix

TAU = 2*pi
X, Y, Z = V((1,0,0)), V((0,1,0)), V((0,0,1))
GEO = {}
GROUP = ''
SCALE = 1.0


def group(label):
    global GROUP
    GROUP = label


def emit(m, vertices, faces, tex=None, smooth=False):
    # Keep cohesive components together while preserving UV corners and creases.
    pts, polys, charts, mats, soft = GEO.setdefault(GROUP, ([],[],[],[],[]))
    start = len(pts)
    p = [V(u) for u in vertices]
    pts.extend(tuple(v*SCALE) for v in p)
    for k,f in enumerate(faces):
        polys.append(tuple(start+i for i in f))
        mats.append(m)
        soft.append(smooth[k] if isinstance(smooth,list) else smooth)
        if tex is not None and tex[k] is not None:
            charts.extend(tex[k])
        else:
            n = (p[f[1]]-p[f[0]]).cross(p[f[2]]-p[f[0]])
            ax = max(range(3),key=lambda i:abs(n[i]))
            u,v = [(1,2),(0,2),(0,1)][ax]
            charts.extend((p[i][u]*2.5,p[i][v]*2.5) for i in f)


def assemble():
    for label,(pts,polys,charts,keys,soft) in GEO.items():
        mesh = bpy.data.meshes.new(label)
        mesh.from_pydata(pts,[],polys)
        ids = {}
        for k in keys:
            if k not in ids:
                ids[k] = len(ids)
                mesh.materials.append(k)
        layer = mesh.uv_layers.new(name='Grain')
        layer.data.foreach_set('uv',[a for pair in charts for a in pair])
        mesh.polygons.foreach_set('material_index',[ids[k] for k in keys])
        mesh.polygons.foreach_set('use_smooth',soft)
        mesh.update()
        obj = bpy.data.objects.new(label,mesh)
        bpy.context.scene.collection.objects.link(obj)


def basis(normal):
    w = V(normal).normalized()
    u = (Y if abs(w.y)<.9 else Z).cross(w).normalized()
    return u, w.cross(u), w


def loft(m, rows, end=True, smooth=True, repeats=None, vscale=2.5, closed=False, planar=None):
    """Skin rows of circular sections. Caps are planar and side UVs follow the surface."""
    n = len(rows[0])
    pts = [V(c) for ring in rows for c in ring]
    perimeter = [0]
    for j in range(n):
        perimeter.append(perimeter[-1]+(pts[j]-pts[(j+1)%n]).length)
    rep = max(1,round(perimeter[-1]*vscale)) if repeats is None else repeats
    u = [x*rep/perimeter[-1] for x in perimeter]
    faces, uv, shading = [],[],[]
    v = 0
    for k in range(len(rows)-1+int(closed)):
        a, b = k*n, ((k+1)%len(rows))*n
        h = v+(pts[b]-pts[a]).length*vscale
        for j in range(n):
            l = (j+1)%n
            f = (a+j,a+l,b+l,b+j)
            faces.append(f)
            uv.append([planar(pts[i]) for i in f] if planar else
                      [(u[j],v),(u[j+1],v),(u[j+1],h),(u[j],h)])
            shading.append(smooth[k] if isinstance(smooth,list) else smooth)
        v = h
    if end and not closed:
        for f in (tuple(reversed(range(n))),tuple(range(len(pts)-n,len(pts)))):
            faces.append(f)
            uv.append([planar(pts[i]) for i in f] if planar else None)
            shading.append(False)
    emit(m,pts,faces,uv,shading)


def turn(m, center, profile, n=32, axis=Z, closed=False, smooth=True, planar=None, phase=0):
    u,v,w = basis(axis)
    c = V(center)
    dirs = [u*cos(TAU*j/n+phase)+v*sin(TAU*j/n+phase) for j in range(n)]
    rows = [[c+h*w+r*d for d in dirs] for r,h in profile]
    loft(m,rows,closed=closed,smooth=smooth,planar=planar)


def axle(m, a, b, r, n=16, bevel=0):
    a, b = V(a), V(b)
    L = (b-a).length
    q = min(bevel,L*.33,r*.42)
    profile = [(r-q,0),(r,q),(r,L-q),(r-q,L)] if q else [(r,0),(r,L)]
    turn(m,a,profile,n,b-a,smooth=(n>8))


def drum(m, c, radius, length, n=32, axis=Z, bevel=0):
    off = V(axis).normalized()*(length*.5)
    axle(m,V(c)-off,V(c)+off,radius,n,bevel)


def halo(m,c,r,t,n=32,axis=Z,seg=6):
    turn(m,c,[(r+t*cos(TAU*i/seg),t*sin(TAU*i/seg)) for i in range(seg)],n,axis,True)


def box(m,c,size,ch=0,rot=None):
    a,b,h = (x*.5 for x in size)
    c = V(c)
    rows = []
    cut = min(ch,a*.48,b*.48,h*.48)
    for z,q in ([(-h,cut),(-h+cut,0),(h-cut,0),(h,cut)] if cut else [(-h,0),(h,0)]):
        xx,yy = a-q,b-q
        row=[]
        for sx,sy in ((1,1),(-1,1),(-1,-1),(1,-1)):
            if cut:
                r = cut - q*.7
                ends = ((xx,yy-r),(xx-r,yy))
                if sx*sy<0: ends = ends[::-1]
            else:
                ends = ((xx,yy),)
            for x,y in ends:
                pt = V((sx*x,sy*y,z))
                row.append(c+(rot@pt if rot else pt))
        rows.append(row)
    loft(m,rows,smooth=False)


def radial(a):
    return X*cos(a)+Y*sin(a)


def sweep(m,pts,radii,segments,hollow):
    # Interpolate the original section anchors. The local Y axis is
    # constant along each curve and the throat turns back inside the lip.
    path=[V(p) for p in pts]
    centres=[]
    widths=[]
    for i in range(len(path)-1):
        p,q=path[i],path[i+1]
        u=.5*(q-path[max(0,i-1)])
        v=.5*(path[min(len(path)-1,i+2)]-p)
        for k in range(4):
            t=k/4
            centres.append(p+(q-p)*t*t*(3-2*t)+t*(1-t)*((1-t)*u-t*v))
            widths.append(radii[i]*(1-t)+radii[i+1]*t)
    centres.append(path[-1])
    widths.append(radii[-1])
    rows=[]
    bore=[]
    for j,(p,r) in enumerate(zip(centres,widths)):
        side=(centres[min(len(centres)-1,j+1)]-centres[max(j-1,0)]).normalized().cross(Y)
        dirs=[Y*cos(TAU*k/segments)+side*sin(TAU*k/segments)*(1 if hollow else 1.109) for k in range(segments)]
        rows.append([p+d*r for d in dirs])
        if hollow and j>=len(centres)-7:
            bore.append([p+d*(r-.003) for d in dirs])
    loft(m,rows+list(reversed(bore)))



def build():
    steel_black = _pbr_textures(
        "MatteBlackSteel", (0.06, 0.062, 0.068), roughness=0.42, metallic=0.55,
        grain_scale=18.0, grain_amp=0.08, streak_x=3.2, streak_y=0.8,
        normal_strength=0.45, coat=0.18, coat_rough=0.28, tex_sz=128,
    )
    steel_satin = _pbr_textures(
        "SatinSteel", (0.68, 0.70, 0.72), roughness=0.26, metallic=0.92,
        grain_scale=20.0, grain_amp=0.07, streak_x=3.5, streak_y=0.6,
        normal_strength=0.40, coat=0.25, coat_rough=0.15, tex_sz=96,
    )
    brass = _pbr_textures(
        "BrushedBrass", (0.84, 0.65, 0.25), roughness=0.22, metallic=0.93,
        grain_scale=18.0, grain_amp=0.07, streak_x=3.0, streak_y=0.7,
        normal_strength=0.45, coat=0.35, coat_rough=0.14, tex_sz=96,
    )
    walnut = _pbr_textures(
        "OiledWalnut", (.47,.249,.097), roughness=0.34, metallic=0.0,
        grain_scale=9.0, grain_amp=0.18, streak_x=4.5, streak_y=0.7,
        normal_strength=0.55, coat=0.32, coat_rough=0.18, tex_sz=128,
    )
    rubber = _pbr_textures(
        "BaseRubber", (0.04, 0.04, 0.042), roughness=0.82, metallic=0.0,
        grain_scale=24.0, grain_amp=0.10, normal_strength=0.50, tex_sz=64,
    )

    # 1. Grounded rubber pad + satin steel induction base
    _add_lathe("RubberBasePad", [
        (0.0, 0.0), (0.195, 0.0), (0.198, 0.014), (0.192, 0.026), (0.0, 0.026),
    ], 36, rubber)
    _add_lathe("SteelInductionBase", [
        (0.0, 0.020), (0.214, 0.020), (0.222, 0.038), (0.220, 0.064), (0.212, 0.070), (0.0, 0.070),
    ], 44, steel_satin)

    # 2. Tapered matte blackened steel kettle body
    _add_lathe("KettleBody", [
        (0.0, 0.058), (0.214, 0.058), (0.228, 0.095), (0.225, 0.190),
        (0.210, 0.330), (0.190, 0.480), (0.186, 0.520), (0.172, 0.525),
        (0.162, 0.510), (0.0, 0.505),
    ], 48, steel_black)

    # 3. Brushed brass upper rim ring
    _add_lathe("BrassRimRing", [
        (0.168, 0.514), (0.186, 0.514), (0.189, 0.522), (0.185, 0.529), (0.168, 0.528), (0.168, 0.514),
    ], 40, brass)

    # 4. Vented domed lid + 3 brass vent grommets + walnut/brass finial
    _add_lathe("VentedLidDome", [
        (0.0, 0.506), (0.168, 0.506), (0.168, 0.524), (0.145, 0.538),
        (0.105, 0.556), (0.055, 0.568), (0.0, 0.571),
    ], 44, steel_black)
    for k in range(3):
        ang = k * (2.0 * math.pi / 3.0) + 0.35
        _add_lathe(f"LidVentGrommet_{k}", [
            (0.0, -0.020), (0.013, -0.020), (0.013, 0.008), (0.008, 0.011), (0.0, 0.011),
        ], 18, brass, loc=(0.088 * math.cos(ang), 0.088 * math.sin(ang), 0.556))

    _add_lathe("LidFinialStem", [
        (0.0, 0.560), (0.034, 0.560), (0.030, 0.574), (0.016, 0.594), (0.022, 0.614), (0.0, 0.614),
    ], 32, brass)
    _add_lathe("LidFinialWalnutKnob", [
        (0.0, 0.606), (0.024, 0.606), (0.048, 0.625), (0.050, 0.648),
        (0.042, 0.669), (0.022, 0.678), (0.0, 0.678),
    ], 36, walnut)
    _add_lathe("LidFinialMedallion", [
        (0.0, 0.673), (0.021, 0.673), (0.020, 0.680), (0.011, 0.683), (0.0, 0.683),
    ], 24, brass)

    # 5. S-curved hollow gooseneck spout + brass collar + steel tip ring
    spout_pts = [
        (0.185, 0.0, 0.145), (0.250, 0.0, 0.138), (0.305, 0.0, 0.175),
        (0.340, 0.0, 0.255), (0.365, 0.0, 0.360), (0.390, 0.0, 0.465),
        (0.418, 0.0, 0.535), (0.445, 0.0, 0.562), (0.456, 0.0, 0.565),
    ]
    spout_rads = [0.031, 0.027, 0.023, 0.020, 0.018, 0.016, 0.015, 0.014, 0.013]

    _add_lathe("SpoutBaseCollar", [
        (0.0, -0.025), (0.044, -0.025), (0.042, 0.012), (0.032, 0.038), (0.0, 0.044),
    ], 28, brass, loc=(0.220, 0.0, 0.142), rot=(0.0, math.pi * 0.5, 0.0))
    _add_lathe("SpoutTipTrimRing", [
        (0.012, -0.006), (0.017, -0.006), (0.017, 0.005), (0.013, 0.006), (0.012, 0.006),
    ], 24, steel_satin, loc=(0.453, 0.0, 0.564), rot=(0.0, math.pi * 0.42, 0.0))

    # 6. Counterbalanced oiled walnut handle with tang, rivets, collar & counterweight
    _add_bevel_box("HandleMountTang", (0.110, 0.048, 0.044), loc=(-0.215, 0.0, 0.420), bevel=0.008, segs=2, mat=steel_black)
    _add_lathe("HandleBrassCollar", [
        (0.0, -0.028), (0.025, -0.028), (0.025, 0.028), (0.0, 0.028),
    ], 22, brass, loc=(-0.265, 0.0, 0.420), rot=(0.0, math.pi * 0.5, 0.0))
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        _add_lathe(f"HandleRivet_{side}", [
            (0.0, -0.005), (0.009, -0.005), (0.009, 0.004), (0.0, 0.005),
        ], 16, brass, loc=(-0.265, sgn * 0.024, 0.420), rot=(sgn * math.pi * 0.5, 0.0, 0.0))

    handle_pts = [
        (-.267,0,.42),(-.322,0,.446),(-.378,0,.426),
        (-0.388, 0.0, 0.370), (-0.388, 0.0, 0.290), (-0.376, 0.0, 0.210),
        (-0.352, 0.0, 0.145), (-0.335, 0.0, 0.125),
    ]
    handle_rads = [0.021,.03,.037,.035,.032,.03,.028,.025]

    _add_lathe("HandleBrassCounterweight", [
        (0.0, -0.014), (0.032, -0.014), (0.032, 0.010), (0.024, 0.020), (0.0, 0.020),
    ], 24, brass, loc=(-.332, 0., .121), rot=(0.,-.683,0.))


    GEO.clear()
    group('Neck - drawn tube with rolled and lined end')
    sweep(steel_black,spout_pts,spout_rads,18,True)
    group('Grip - swept walnut')
    sweep(walnut,handle_pts,handle_rads,15,False)
    for j in range(3):
        a=j*TAU/3+.35
        drum(rubber,.088*radial(a)+.568*Z,.006,.005,12)
    group('Mounts - collar ferrules and steel pin')
    for x in (-.286,-.251):
        drum(steel_black,(x,0,.42),.026,.004,18,X)
    for side in (-1,1):
        drum(brass,(-.374,side*.033,.42),.012,.012,16,Y,.002)
        box(steel_black,(-.374,side*.04,.42),(.014,.003,.003))
    drum(steel_satin,(-.327,0,.113),.025,.012,16,(.651,0,-.771))
    halo(steel_black,(0,0,.047),.221,.004,40,Z,5)
    assemble()
    _ground_scene()
