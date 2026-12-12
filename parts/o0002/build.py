"""Deterministic Blender 5.3.0 builder for o0002: Brass Banker Desk Lamp."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=14.0,
                  grain_amp=0.06, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.38, coat=0.0, coat_rough=0.12, tex_sz=96, emissive=None):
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
    if emissive is not None:
        bsdf.inputs["Emission Color"].default_value = (*emissive, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 1.6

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
            dx = (h_grid[y][xp] - h_grid[y][xm]) * 1.1
            dy = (h_grid[yp][x] - h_grid[ym][x]) * 1.1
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


def _finish_mesh(bm, name, mat, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), uv_scale=2.5, smooth=True):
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


def oval(m, c, radii, n=12, k=6, rot=None):
    x,y,z = radii
    c = V(c)
    u,v,w = (rot@X,rot@Y,rot@Z) if rot else (X,Y,Z)
    dirs = [u*(x*cos(TAU*j/n))+v*(y*sin(TAU*j/n)) for j in range(n)]
    rows = []
    for i in range(k):
        a = pi*((i+.5)/k-.5)
        rows.append([c+w*(z*sin(a))+d*cos(a) for d in dirs])
    loft(m,rows)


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



def build():
    brass = _pbr_textures(
        "PolishedBrass", (0.871, 0.64, 0.303), roughness=0.20, metallic=0.93,
        grain_scale=16.0, grain_amp=0.06, streak_x=2.8, streak_y=0.7,
        normal_strength=0.38, coat=0.38, coat_rough=0.12, tex_sz=96,
    )
    bronze = _pbr_textures(
        "AntiqueBronze", (0.36, 0.26, 0.14), roughness=0.36, metallic=0.82,
        grain_scale=18.0, grain_amp=0.08, normal_strength=0.45, coat=0.20, coat_rough=0.20, tex_sz=96,
    )
    emerald = _pbr_textures(
        "EmeraldCasedGlass", (0.029, 0.373, 0.193), roughness=0.10, metallic=0.04,
        grain_scale=10.0, grain_amp=0.05, normal_strength=0.15, coat=0.85, coat_rough=0.05, tex_sz=96,
    )
    bulb = _pbr_textures(
        "WarmFilamentBulb", (1.0, 0.92, 0.72), roughness=0.18, metallic=0.0,
        grain_scale=8.0, grain_amp=0.03, normal_strength=0.10, coat=0.50, coat_rough=0.08,
        tex_sz=64, emissive=(1.0, 0.88, 0.58),
    )

    opal = _pbr_textures("MilkGlass", (.949,.895,.77),.24,.015,coat=.61,normal_strength=.09)
    dark = _pbr_textures("Ebonite", (.114,.085,.079),.341,.022,coat=.27)
    _add_lathe("PedestalBase", [
        (0.0, 0.0), (0.24, 0.0), (0.24, 0.025), (0.21, 0.05), (0.19, 0.065),
        (0.14, 0.085), (0.12, 0.10), (0.055, 0.12), (0.042, 0.14), (0.0, 0.14),
    ], 56, brass)
    _add_lathe("LampColumn", [
        (0.0, 0.12), (0.036, 0.12), (0.030, 0.22), (0.045, 0.26), (0.028, 0.30),
        (0.024, 0.56), (0.038, 0.60), (0.026, 0.64), (0.0, 0.64),
    ], 48, brass)

    arm_pts = []
    for i in range(29):
        t = i / 28.0
        ang = t * math.pi * 0.917
        arm_pts.append((0.057 * (1.0 - math.cos(ang)), 0.0, 0.622 + 0.144 * math.sin(ang)))
    _add_tube("GooseneckArm", arm_pts, 0.017, 16, brass)

    head = Vector((0.30, 0.0, 0.69))
    for side in (-1,1):
        # A U-shaped external yoke terminates on the outside of each shade pivot.
        pts = [(.113,0,.669),(.114,.131*side,.663),(.129,.217*side,.666),
               (.167,.259*side,.675),(.214,.273*side,.687),(.3,.273*side,.692)]
        _add_tube(f"ShadeArm_{side}",pts,.0135,16,brass)

    bm = bmesh.new()
    u_segs, v_segs = 52, 11
    length = 0.483
    r_out, r_in = 0.135, 0.122
    outer, inner = [], []
    for vi in range(v_segs + 1):
        y = -length / 2 + length * (vi / v_segs)
        ro, ri = [], []
        for ui in range(u_segs + 1):
            a = -0.15 * math.pi + 1.30 * math.pi * (ui / u_segs)
            ro.append(bm.verts.new((head.x + r_out * math.cos(a), y, head.z - 0.02 + r_out * math.sin(a))))
            ri.append(bm.verts.new((head.x + r_in * math.cos(a), y, head.z - 0.02 + r_in * math.sin(a))))
        outer.append(ro)
        inner.append(ri)
    for vi in range(v_segs):
        for ui in range(u_segs):
            bm.faces.new((outer[vi][ui], outer[vi][ui + 1], outer[vi + 1][ui + 1], outer[vi + 1][ui]))
            bm.faces.new((inner[vi][ui], inner[vi + 1][ui], inner[vi + 1][ui + 1], inner[vi][ui + 1]))
    for vi in range(v_segs):
        bm.faces.new((outer[vi][0], outer[vi + 1][0], inner[vi + 1][0], inner[vi][0]))
        bm.faces.new((outer[vi][u_segs], inner[vi][u_segs], inner[vi + 1][u_segs], outer[vi + 1][u_segs]))
    for ui in range(u_segs):
        bm.faces.new((outer[0][ui], inner[0][ui], inner[0][ui + 1], outer[0][ui + 1]))
        bm.faces.new((outer[v_segs][ui], outer[v_segs][ui + 1], inner[v_segs][ui + 1], inner[v_segs][ui]))
    shade = _finish_mesh(bm, "EmeraldShade", emerald)
    shade.data.materials.append(opal)
    for face in shade.data.polygons:
        if face.index < u_segs*v_segs*2 and face.index % 2:
            face.material_index = 1

    _add_lathe("BulbSocket", [
        (0.0, -0.020), (0.026, -0.020), (0.026, 0.025), (0.0, 0.025),
    ], 24, bronze, loc=(head.x, -0.193, head.z - 0.029), rot=(math.pi * 0.5, 0.0, 0.0))
    _add_sphere("LampBulb", 0.055, 28, 18, loc=(head.x, 0.003, head.z - 0.029), scale=(1.06, 2.42, 1.06), mat=bulb)
    _add_tube("PullChain", [(head.x - 0.032, -.168, .643), (head.x-.032,-.168,.34)], .0019, 10, brass)
    _add_lathe("PullAcorn", [
        (0.0, 0.0), (0.016, 0.015), (0.018, 0.032), (0.008, 0.045), (0.0, 0.048),
    ], 22, brass, loc=(head.x-.032,-.168,.306))


    GEO.clear()
    group('Shade - rounded case ends')
    for side in (-1,1):
        y=side*length/2
        # The rolled shell closes over the white diffusing interior.
        arcs=[]
        for off,r in ((-.009,.121),(.002,.134),(.011,.13),(.016,.119)):
            row=[]
            for j in range(37):
                a=-.15*pi+1.3*pi*j/36
                row.append(V((head.x+r*cos(a),y+side*off,.67+r*sin(a))))
            arcs.append(row if side<0 else row[::-1])
        loft(emerald,arcs,smooth=[False,True,True])
        for radius,off,mat in ((.129,.011,emerald),(.121,.001,opal)):
            arc=[(head.x+radius*cos(a),y+side*off,.67+radius*sin(a)) for a in
                 [-.15*pi+1.3*pi*j/36 for j in range(37)]]
            cable(mat,arc,.004,6)
        centre=V((.3,y,.692))
        group('Yoke - swivel '+str(side))
        turn(brass,centre,[(.042,.006),(.048,.018),(.041,.026),(.031,.037),
                           (.031,.046),(.021,.053)],32,Y*side)
        drum(bronze,centre+side*.054*Y,.024,.015,24,Y,.003)
        drum(brass,centre+side*.064*Y,.014,.015,20,Y,.003)
        box(dark,centre+side*.073*Y,(.018,.003,.004))
        group('Shade - rounded case ends')
    for i in (-1,1):
        x=head.x+i*r_out*cos(-.15*pi)
        z=.67+r_out*sin(-.15*pi)
        axle(emerald,(x,-.246,z),(x,.246,z),.007,12)
        axle(opal,(x-i*.009,-.24,z),(x-i*.009,.24,z),.0045,10)
    group('Shade - horizontal porcelain socket')
    turn(opal,(.3,0,.661),[(.017,-.239),(.042,-.212),(.047,-.166),(.037,-.133),
                          (.038,-.12)],20,Y)
    drum(bronze,(.3,-.134,.661),.041,.024,24,Y,.003)
    drum(brass,(.3,-.167,.661),.053,.018,22,Y,.003)
    group('Pull - brass beads')
    for j in range(19):
        oval(brass,(head.x-.032,-.168,.354+.014*j),(.0057,.0057,.0066),9,5)
    halo(bronze,(head.x-.032,-.168,.331),.017,.0025,18)
    group('Pedestal - reeded neck and turned rings')
    drum(brass,(.114,0,.669),.038,.058,24,Y,.005)
    halo(bronze,(.114,0,.669),.038,.004,26,Y)
    for z,r,t in [(.017,.241,.004),(.052,.206,.005),(.099,.123,.006),
                  (.142,.042,.005),(.244,.041,.004),(.302,.031,.005),(.563,.029,.005),(.61,.037,.004)]:
        halo(bronze,(0,0,z),r,t,36)
    for j in range(14):
        a=TAU*j/14
        d=radial(a)
        axle(brass,.026*d+.314*Z,.024*d+.555*Z,.0032,7)
    for j in range(28):
        a=TAU*j/28
        d=radial(a)
        cable(brass,[.181*d+.066*Z,.164*d+.08*Z,.137*d+.089*Z,.118*d+.096*Z],
              [.004,.007,.006,.003],6)
    assemble()
    _ground_scene()
