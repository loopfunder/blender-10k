"""Deterministic Blender 5.3.0 builder for o0014: Stainless Citrus Juicer."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=14.0,
                  grain_amp=0.08, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.40, coat=0.0, coat_rough=0.14, tex_sz=64):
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


def _add_lathe(name, profile, segs, mat, flute_amp=0.0, flute_n=0):
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        if r <= 1e-5:
            rings.append([bm.verts.new((0.0, 0.0, z))])
        else:
            ring = []
            for s in range(segs):
                a = 2.0 * math.pi * s / segs
                rr = r * (1.0 + flute_amp * math.cos(flute_n * a)) if flute_n > 0 else r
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
    return _finish_mesh(bm, name, mat)


def _add_tube(name, points, radii, segs, mat):
    bm = bmesh.new()
    pts = [Vector(p) for p in points]
    n = len(pts)
    rings = []
    for i, p in enumerate(pts):
        t = (pts[1] - pts[0]).normalized() if i == 0 else (pts[-1] - pts[-2]).normalized() if i == n - 1 else (pts[i + 1] - pts[i - 1]).normalized()
        up = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.92 else Vector((1.0, 0.0, 0.0))
        u = t.cross(up).normalized()
        v = t.cross(u).normalized()
        rad = radii[i] if isinstance(radii, (list, tuple)) else radii
        rings.append([bm.verts.new(p + (u * math.cos(2.0 * math.pi * s / segs) + v * math.sin(2.0 * math.pi * s / segs)) * rad) for s in range(segs)])
    for i in range(n - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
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


def cable(m, line, radius, n=8):
    p = [V(c) for c in line]
    radii = radius if isinstance(radius,list) else [radius]*len(p)
    rows = []
    for i, (a,r) in enumerate(zip(p,radii)):
        d = (p[min(i+1,len(p)-1)]-p[max(i-1,0)]).normalized()
        u = (u-d*u.dot(d)).normalized() if i else basis(d)[0]
        v = d.cross(u)
        rows.append([a+r*(cos(TAU*j/n)*u+sin(TAU*j/n)*v) for j in range(n)])
    loft(m,rows)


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
    mirror = _pbr_textures(
        "MirrorStainless", (0.80, 0.82, 0.84), roughness=0.14, metallic=0.96,
        grain_scale=16.0, grain_amp=0.04, normal_strength=0.25, coat=0.35, coat_rough=0.08, tex_sz=64,
    )
    brushed = _pbr_textures(
        "BrushedSteelTray", (0.72, 0.74, 0.76), roughness=0.28, metallic=0.92,
        grain_scale=22.0, grain_amp=0.08, streak_x=3.0, streak_y=0.6, normal_strength=0.40, tex_sz=64,
    )
    silicone = _pbr_textures(
        "NonSlipSilicone", (0.10, 0.11, 0.12), roughness=0.84, metallic=0.0,
        grain_scale=24.0, grain_amp=0.08, normal_strength=0.45, tex_sz=64,
    )

    _add_lathe("SiliconeBasePad", [
        (0.0, 0.0), (0.188, 0.0), (0.194, 0.014), (0.186, 0.024), (0.0, 0.024),
    ], 48, silicone)

    _add_lathe("CatchBasinBowl", [
        (0.0, 0.018), (0.184, 0.018), (0.240, 0.058), (0.268, 0.140),
        (0.264, 0.230), (0.282, 0.256), (0.278, 0.268), (0.246, 0.264),
        (0.242, 0.140), (0.190, 0.042), (0.0, 0.042),
    ], 56, mirror)

    handle=[
        (-0.252, 0.0, 0.228),
        (-0.320, 0.0, 0.232),
        (-0.362, 0.0, 0.185),
        (-0.360, 0.0, 0.125),
        (-0.315, 0.0, 0.082),
        (-0.235, 0.0, 0.086),
    ]

    for i in range(6):
        ang = i * math.pi / 3.0
        ca, sa = math.cos(ang), math.sin(ang)
        _add_tube(f"StrainerRib_{i}", [
            (0.125 * ca, 0.125 * sa, 0.286),
            (0.258 * ca, 0.258 * sa, 0.285),
        ], 0.0065, 9, mirror)

    reamer_profile = [(0.0, 0.288), (0.134, 0.288), (0.136, 0.322)]
    for i in range(11):
        t = i / 10.0
        ang = t * math.pi * 0.48
        r = .127 * math.cos(ang) + .007
        z = 0.325 + 0.232 * math.sin(ang)
        reamer_profile.append((r, z))
    reamer_profile.append((0.0, 0.565))
    _add_lathe("FlutedReamerCone", reamer_profile, 60, mirror, flute_amp=.166, flute_n=10)


    GEO.clear()
    group('Basin - pouring chute with hemmed edges')
    rows=[]
    for x,w,h,drop in ((.253,.081,.253,.061),(.275,.062,.277,.053),(.306,.044,.296,.035),(.338,.029,.306,.017)):
        row=[V((x,w*(j/6-1),h-drop*(1-(j/6-1)**2))) for j in range(13)]
        rows.append(row+[p-Z*.008 for p in row[::-1]])
    loft(mirror,[row[::-1] for row in rows])
    for side in (-1,1):
        cable(mirror,[r[0 if side<0 else 12] for r in rows],.005,8)
    group('Harness - cast grip and studs')
    sweep(brushed,handle,[.019,.018,.016,.016,.016,.019],14,False)
    for x,z in ((-.263,.223),(-.245,.083)):
        drum(mirror,(x,0,z),.034,.019,18,X,.003)
    group('Strainer - punched tapered slots')
    turn(brushed,(0,0,0),[(.241,.277),(.265,.247),(.288,.258),(.286,.295),(.267,.305),(.252,.294),(.245,.286)],52,closed=True)
    turn(brushed,(0,0,0),[(.155,.271),(.155,.28),(.138,.298),(.111,.298)],48)
    # Each aperture is a loop of top and bottom shoulders joined through
    # the sheet, leaving the collection vessel visible below.
    for i in range(36):
        a=TAU*(i+.5)/36
        pts=[]
        for inner,bottom in ((0,0),(1,0),(1,1),(0,1)):
            for j in range(10):
                phi=TAU*j/10
                x,y=cos(phi),sin(phi)
                if inner:
                    r=.197+.034*x
                    t=.051*y
                else:
                    r=.198+.046*max(-1,min(1,1.23607*x))
                    t=pi/36*max(-1,min(1,1.702*y))
                z=.28+.089*(r-.154)-.009*bottom
                pts.append(r*radial(a+t)+Z*z)
        faces=[]
        for k in range(3):
            for j in range(10):
                p=10*k+j
                q=10*k+(j+1)%10
                faces.append((p,q,q+10,p+10))
        emit(brushed,pts,faces)
    assemble()
    _ground_scene()
