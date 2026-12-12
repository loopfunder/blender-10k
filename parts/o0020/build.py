"""Deterministic Blender 5.3.0 builder for o0020: Storm Hurricane Oil Lantern."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=14.0,
                  grain_amp=0.08, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.40, coat=0.0, coat_rough=0.14, tex_sz=64,
                  emissive=None, emissive_strength=1.0):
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
        bsdf.inputs["Emission Strength"].default_value = emissive_strength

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


def sat(a):
    return min(1.0, max(0.0, a))


def seed(i, j=0):
    n = (i*198491317 ^ j*6542989 ^ 0x85157af5) & 0xffffffff
    n = ((n ^ (n >> 16))*0x7feb352d) & 0xffffffff
    n = ((n ^ (n >> 15))*0x846ca68b) & 0xffffffff
    return ((n ^ (n >> 16)) & 65535)/65535


def cloud(u, v, nx, ny):
    # Seamless value noise, including the central differences on the map border.
    x, y = u*nx, v*ny
    ix, iy = floor(x), floor(y)
    a, b = x-ix, y-iy
    a, b = a*a*(3-2*a), b*b*(3-2*b)
    i, j, k, l = ix%nx, (ix+1)%nx, iy%ny, (iy+1)%ny
    return ((1-b)*((1-a)*seed(i,k)+a*seed(j,k)) +
            b*((1-a)*seed(i,l)+a*seed(j,l)))-.5


def finish(name, rgb, r, metal=0, kind='cast', sz=128, coat=0, strength=.32, paint=None):
    """Bake periodic diffuse, packed roughness/metal and tangent-space relief maps."""
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    shader = nt.nodes.get('Principled BSDF')
    if coat:
        shader.inputs['Coat Weight'].default_value = coat
        shader.inputs['Coat Roughness'].default_value = .18
    alb, orm, normals, levels = [], [], [], []
    for j in range(sz):
        v = (j+.5)/sz
        for i in range(sz):
            u = (i+.5)/sz
            n = seed(i,j)-.5
            a = cloud(u,v,5,5)
            b = cloud(u,v,21,21)
            c = cloud(u,v,63,63)
            if paint:
                color, rough, h = paint(u,v,a,b,c,n)
            else:
                if kind == 'wood':
                    # Quarter sawn grain with wandering medullary streaks and open pores.
                    w = v + .052*a + .01*sin(2*TAU*u) + .004*b
                    rings = sin(23*TAU*w + 2.1*sin(6*TAU*w))
                    pore = max(0, cloud(u,w,15,102)*3-.61)
                    t = .33*a+.12*b+.13*rings+.19*cloud(u,w,5,96)-.56*pore+.10*n
                    h = .05*rings+.035*n-.19*pore
                elif kind == 'turned':
                    t = .12*a+.06*b+.058*n+.046*sin(TAU*(v*58+.03*b))
                    h = .06*sin(TAU*(v*58+.03*b))+.042*n
                elif kind == 'ore':
                    # Interlocking mineral grain and pitted seams.
                    pit = max(0,-.44-c-.25*b-.17*n)
                    t = .4*a+.34*b+.28*c+.18*n-1.8*pit
                    h = .22*a+.24*b+.15*c+.14*n-.8*pit
                else:
                    t = .14*a+.11*b+.072*c+.06*n
                    h = .06*a+.03*b+.07*c+.047*n
                rough = r - t*.19 + .072*b + .037*n
                color = [channel*(1+t) for channel in rgb]
            alb.extend((sat(color[0]),sat(color[1]),sat(color[2]),1.))
            orm.extend((1.,sat(rough),metal,1.))
            levels.append(h)
    for j in range(sz):
        for i in range(sz):
            a = levels[j*sz+(i-1)%sz]-levels[j*sz+(i+1)%sz]
            b = levels[((j-1)%sz)*sz+i]-levels[((j+1)%sz)*sz+i]
            d = .5/sqrt(1+a*a+b*b)
            normals.extend((.5+a*d,.5+b*d,.5+d,1.))
    def sampler(tag, data, y):
        im = bpy.data.images.new(name.replace(' ','-')+'-'+tag,width=sz,height=sz,alpha=False)
        if tag != 'Color':
            im.colorspace_settings.name = 'Non-Color'
        im.pixels.foreach_set(data)
        node = nt.nodes.new('ShaderNodeTexImage')
        node.location = (-860,y)
        node.image = im
        return node.outputs['Color']
    link = nt.links.new
    link(sampler('Color',alb,420),shader.inputs['Base Color'])
    sep = nt.nodes.new('ShaderNodeSeparateColor')
    sep.location = (-515,0)
    link(sampler('Surface',orm,20),sep.inputs['Color'])
    link(sep.outputs['Green'],shader.inputs['Roughness'])
    link(sep.outputs['Blue'],shader.inputs['Metallic'])
    nm = nt.nodes.new('ShaderNodeNormalMap')
    nm.location = (-515,-340)
    nm.inputs['Strength'].default_value = strength
    link(sampler('Normal',normals,-400),nm.inputs['Color'])
    link(nm.outputs['Normal'],shader.inputs['Normal'])
    return mat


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
    enamel = _pbr_textures(
        "EnamelForestGreen", (.051,.297,.213), roughness=0.22, metallic=0.12,
        grain_scale=14.0, grain_amp=0.06, normal_strength=0.28, coat=0.72, coat_rough=0.08, tex_sz=64,
    )
    brass = _pbr_textures(
        "AgedLanternBrass", (0.80, 0.60, 0.22), roughness=0.26, metallic=0.92,
        grain_scale=18.0, grain_amp=0.08, normal_strength=0.38, coat=0.28, coat_rough=0.14, tex_sz=64,
    )
    glass = _pbr_textures(
        "HurricaneGlassGlobe", (.486,.579,.563), roughness=0.06, metallic=0.05,
        grain_scale=10.0, grain_amp=0.03, normal_strength=0.10, coat=.735, coat_rough=0.04, tex_sz=64,
    )
    flame = _pbr_textures(
        "WickFlameCore", (1.0, 0.74, 0.26), roughness=0.20, metallic=0.0,
        grain_scale=8.0, grain_amp=0.05, normal_strength=0.10, tex_sz=64,
        emissive=(1.,.446,.059), emissive_strength=5.1,
    )

    _add_lathe("EnamelFuelFount", [
        (0.,0.),(.244,0.),(.263,.012),(.263,.026),(.244,.036),(.253,.132),
        (0.245, 0.200), (0.195, 0.255), (0.138, 0.280), (0.0, 0.280),
    ], 48, enamel)

    _add_lathe("BrassFuelCap", [
        (0.0, -0.012), (0.030, -0.012), (0.032, 0.015), (0.026, 0.024), (0.0, 0.024),
    ], 24, brass, loc=(0.,-.194,.266), rot=(.54, 0.0, 0.0))

    _add_lathe("BurnerGalleryCollar", [
        (0.0, 0.272), (0.146, 0.272), (0.156, 0.305), (0.148, 0.355),
        (0.128, 0.370), (0.0, 0.370),
    ], 36, brass)

    _add_lathe("WickAdjustWheel", [
        (0.0, -0.036), (0.008, -0.036), (0.008, -0.008), (0.028, -0.008), (0.028, 0.008), (0.0, 0.008),
    ], 24, brass, loc=(0.0, 0.168, 0.320), rot=(-math.pi * 0.5, 0.0, 0.0))

    _add_lathe("WickHolderCone", [
        (0.0, 0.360), (0.028, 0.360), (0.022, 0.405), (0.0, 0.405),
    ], 20, brass)

    _add_lathe("GlassChimneyGlobe", [
        (0.0, 0.362), (0.118, 0.362), (.158,.421),(.181,.468),(.195,.547),
        (0.186, 0.665), (0.148, 0.765), (0.124, 0.835), (0.0, 0.835),
    ], 44, glass)

    for side in (-1, 1):
        tube_pts = [
            (side * 0.220, 0.0, 0.200),
            (side * 0.268, 0.0, 0.275),
            (side * 0.278, 0.0, 0.460),
            (side * 0.268, 0.0, 0.675),
            (side * 0.230, 0.0, 0.835),
            (side * 0.165, 0.0, 0.925),
            (side * 0.110, 0.0, 0.955),
        ]
        _add_tube(f"SideAirTube_{side}", tube_pts, 0.024, 12, enamel)

    bail_pts = []
    for i in range(25):
        t = i / 24.0
        ang = t * math.pi
        x = 0.175 * math.cos(ang)
        z = 0.938 + 0.315 * math.sin(ang)
        bail_pts.append((x, 0.0, z))



    GEO.clear()
    glass.node_tree.nodes.get('Principled BSDF').inputs['Alpha'].default_value=.22
    glass.surface_render_method='BLENDED'
    carbon=finish('Burnished charcoal',(.071,.067,.054),.471,metal=.51)
    group('Chimney - wire cage with crossed supports')
    halo(brass,(0,0,.558),.205,.006,36,Z,6)
    for i in range(4):
        a=TAU*i/4+pi/4
        pts=[r*radial(a+(.16 if i%2 else -.16)*(z-.558)*4)+Z*z for r,z in ((.133,.353),(.175,.417),(.199,.49),(.205,.558),(.198,.654),(.158,.764),(.134,.839))]
        cable(brass,pts,.0065,8)
    group('Burner - vent slots, wick and swept flame')
    for i in range(19):
        a=TAU*i/19
        box(carbon,.152*radial(a)+Z*.328,(.008,.017,.028),.003,Matrix.Rotation(a,3,'Z'))
    turn(carbon,(0,0,0),[(.081,.359),(.058,.385),(.027,.394)],24)
    box(carbon,(0,0,.409),(.031,.01,.031))
    rows=[]
    for x,r,z in ((0,.008,.414),(-.005,.028,.435),(-.004,.036,.462),(.002,.031,.493),(.017,.02,.527),(.022,.01,.553),(.015,.002,.589)):
        rows.append([X*x+Z*z+r*radial(TAU*j/16) for j in range(16)])
    loft(flame,rows)
    group('Head - raised cap above open vent slots')
    turn(enamel,(0,0,0),[(.122,.818),(.14,.821),(.166,.857),(.164,.875),(.14,.898),(.213,.923),(.212,.942),(.146,.945)],44)
    turn(carbon,(0,0,0),[(.102,.938),(.094,1.012)],28)
    for i in range(14):
        a=i*TAU/14
        rows=[]
        for r,h in ((.143,.939),(.12,.994)):
            rows.append([radial(a+t)*d+Z*h for d,t in ((r-.015,-.11),(r,-.11),(r,.11),(r-.015,.11))])
        loft(enamel,rows,smooth=False)
    turn(enamel,(0,0,0),[(.15,.993),(.151,1.007),(.114,1.021),(.086,1.049),(.046,1.067),(.021,1.069)],40)
    for side in (-1,1):
        drum(carbon,(side*.174,0,.938),.025,.076,14,Y)
        drum(brass,(side*.174,-.035,.938),.019,.017,14,Y,.002)
        box(carbon,(side*.174,-.045,.938),(.022,.003,.005))
    group('Bail - swept brass arch')
    cable(brass,bail_pts,.0087,10)
    for side in (-1,1):
        oval(enamel,(side*.219,0,.207),(.035,.034,.04),12,6)
    group('Fount - formed bead')
    halo(enamel,(0,0,.141),.249,.009,44,Z,5)
    assemble()
    _ground_scene()
