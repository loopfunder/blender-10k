"""Deterministic Blender 5.3.0 builder for o0001: Espresso Moka Pot."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=14.0,
                  grain_amp=0.06, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.40, coat=0.0, coat_rough=0.15, tex_sz=96):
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
    def circle(i):
        if not smooth:
            return (i // 2 + .5) * math.pi / 4 + (.031 if i % 2 else -.031)
        return 2.0 * math.pi * i / segs
    for r, z in profile:
        if r <= 1e-5:
            rings.append([bm.verts.new((0.0, 0.0, z))])
        else:
            rings.append([bm.verts.new((r * math.cos(circle(s)), r * math.sin(circle(s)), z)) for s in range(segs)])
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
        rings.append([bm.verts.new(p + (u * math.cos(circle(s)) + v * math.sin(circle(s))) * rad) for s in range(segs)])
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


def beam(m,a,b,width,depth=None,ch=0):
    p,q = V(a),V(b)
    u,v,w = basis(q-p)
    box(m,(p+q)*.5,(width,depth or width,(q-p).length),ch,Matrix((u,v,w)).transposed())


def radial(a):
    return X*cos(a)+Y*sin(a)



def build():
    alu = _pbr_textures(
        "BrushedAluminum", (0.76, 0.78, 0.80), roughness=0.24, metallic=0.92,
        grain_scale=18.0, grain_amp=0.07, streak_x=3.0, streak_y=0.6,
        normal_strength=0.46, coat=0.12, coat_rough=0.14, tex_sz=96,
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
        (0.0, 0.0), (0.229, 0.0), (0.241, 0.013), (0.241, 0.029), (0.237, 0.049),
        (0.207, 0.190), (0.18, 0.293), (0.172, 0.302), (0.157, 0.31), (0.151, 0.320), (0.0, 0.320),
    ], 16, alu, smooth=False)
    # 2. Knurled decorative waist ring & silicone seal
    _add_lathe("WaistSealRing", [
        (0.0, 0.312), (0.158, 0.312), (0.158, 0.346), (0.0, 0.346),
    ], 64, gasket)
    _add_lathe("WaistCollar", [
        (0.142, 0.315), (0.17, 0.319), (0.172, 0.323), (0.172, 0.339), (0.17, 0.343), (0.142, 0.347),
    ], 64, alu)

    # 3. Domed octagonal lid + hinge barrel + turned Bakelite finial knob
    _add_lathe("MokaLid", [
        (0.0, 0.740), (0.219, 0.74), (0.221, 0.752), (0.214, 0.759), (0.184, 0.772), (0.069, 0.817), (0.042, 0.82), (0.0, 0.82),
    ], 16, alu, smooth=False)
    _add_lathe("LidHingePin", [
        (0.0, -0.045), (0.014, -0.045), (0.014, 0.045), (0.0, 0.045),
    ], 32, alu, loc=(-0.211, 0.0, 0.745), rot=(math.pi * 0.5, 0.0, 0.0))
    _add_lathe("MokaKnob", [
        (0.0, 0.811), (0.035, 0.811), (0.032, 0.855), (0.039, 0.878),
        (0.062, 0.907), (0.062, 0.938), (0.055, 0.946), (0.0, 0.946),
    ], 36, bakelite)

    # 6. Brass safety pressure valve on lower boiler + handle pin
    _add_lathe("SafetyValve", [
        (0.0, -0.020), (0.028, -0.020), (0.028, 0.010), (0.025, 0.026),
        (0.020, 0.042), (0.010, 0.046), (0.0, 0.046),
    ], 40, brass, loc=(0.203, 0.0, 0.210), rot=(0.0, math.pi * 0.5, 0.0))
    _add_lathe("HandlePivotRivet", [
        (0.0, -0.028), (0.010, -0.028), (0.010, 0.028), (0.0, 0.028),
    ], 24, brass, loc=(-0.180, 0.0, 0.692), rot=(math.pi * 0.5, 0.0, 0.0))


    GEO.clear()
    # A folded channel rather than a plugged round tube. Its inside skin
    # runs below the level of the lid and merges into the collector wall.
    group('Collector - folded lip')
    profile=[(.153,.336,0),(.166,.347,0),(.181,.446,0),(.201,.611,0),(.211,.68,.035),
             (.218,.733,.077),(.217,.744,.089),(.198,.744,.089),(.196,.733,.074),
             (.181,.68,.033),(.174,.613,0),(.159,.521,0)]
    rows=[]
    for radius,z,pour in profile:
        row=[]
        for j in range(16):
            a=(j//2+.5)*pi/4+(.031 if j%2 else -.031)
            row.append(V((radius*cos(a),radius*sin(a),z)))
        row.extend([V((radius*.935+pour*w,y,z+pour*h)) for y,w,h in
                    ((-.056,.39,.023),(-.024,.954,.093),(0,1,.04),(.024,.954,.093),(.056,.39,.023))])
        rows.append(row)
    loft(alu,rows,smooth=False)
    group('Handle - flattened Bakelite grip')
    handle=[(-.148,.667,.036,.041),(-.185,.683,.037,.043),(-.217,.69,.037,.043),
            (-.251,.699,.033,.043),(-.304,.706,.04,.044),(-.336,.687,.04,.044),
            (-.35,.642,.041,.041),(-.354,.587,.038,.038),(-.356,.538,.035,.036),
            (-.349,.49,.033,.036),(-.334,.453,.031,.037),(-.308,.432,.028,.033),
            (-.289,.423,.019,.026)]
    p=[V((x,0,z)) for x,z,u,v in handle]
    rows=[]
    for i,(_,_,r,w) in enumerate(handle):
        tangent=(p[min(i+1,len(p)-1)]-p[max(0,i-1)]).normalized()
        u=tangent.cross(Y)
        rows.append([p[i]+w*Y*cos(a)+r*u*sin(a) for a in
                     [TAU*j/16 for j in range(16)]])
    loft(bakelite,rows)
    group('Lid - leaf hinge and thumb rest')
    for side in (-1,1):
        box(alu,(-.216,side*.034,.723),(.068,.019,.067),.007)
        drum(alu,(-.211,side*.034,.746),.023,.022,16,Y,.004)
        drum(bakelite,(-.211,side*.047,.746),.01,.007,14,Y)
        drum(alu,(-.216,side*.044,.687),.011,.011,18,Y,.002)
    box(alu,(-.223,0,.75),(.067,.049,.024),.005)
    beam(alu,(-.225,0,.748),(-.274,0,.786),.021,.055,.006)
    box(bakelite,(-.276,0,.787),(.055,.078,.026),.009,Matrix.Rotation(.217,3,'Y'))
    for i in range(4):
        drum(bakelite,(-.295+i*.012,0,.802-i*.0026),.0035,.062,8,Y)
    drum(alu,(0,0,.82),.049,.014,24,Z,.003)
    group('Boiler - machined collars')
    drum(alu,(0,0,.311),.176,.011,42,Z,.003)
    drum(alu,(0,0,.351),.171,.013,42,Z,.003)
    for i in range(42):
        a=TAU*i/42
        box(alu,.172*radial(a)+.33*Z,(.005,.011,.015),rot=Matrix.Rotation(a,3,'Z'))
    drum(brass,(.198,0,.21),.041,.027,6,X,.003)
    drum(alu,(.187,0,.21),.044,.018,20,X,.004)
    drum(bakelite,(.249,0,.21),.007,.004,12,X)
    halo(brass,(.245,0,.21),.016,.003,18,X)
    assemble()
    _ground_scene()
