"""Deterministic Blender 5.3.0 builder for o0017: Lever Espresso Machine."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=12.0,
                  grain_amp=0.06, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.5, coat=0.0, coat_rough=0.14, tex_sz=128, dial=False):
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
            idx = (y * tex_sz + x) * 4
            if dial:
                dx = u - 0.5
                dy = v - 0.5
                r = math.hypot(dx, dy)
                ang = math.atan2(dy, dx)
                c = (0.94, 0.91, 0.84)
                if 0.36 < r < 0.42:
                    if -2.2 < ang < -0.8:
                        c = (0.14, 0.48, 0.22)
                    elif 0.5 < ang < 1.8:
                        c = (0.68, 0.14, 0.12)
                    else:
                        c = (0.20, 0.19, 0.17)
                elif 0.30 < r < 0.36 and abs((ang * 12.0) % 1.0 - 0.5) < 0.08:
                    c = (0.12, 0.11, 0.10)
                elif r < 0.04 or (r < 0.32 and abs(ang - 0.95) < 0.05):
                    c = (0.12, 0.10, 0.09)
                alb_px[idx], alb_px[idx + 1], alb_px[idx + 2], alb_px[idx + 3] = c[0], c[1], c[2], 1.0
                orm_px[idx], orm_px[idx + 1], orm_px[idx + 2], orm_px[idx + 3] = 1.0, roughness, metallic, 1.0
                h_grid[y][x] = 0.0
            else:
                p = Vector((u * grain_scale * streak_x + seed_off,
                            v * grain_scale * streak_y + seed_off * 0.7,
                            seed_off * 0.3))
                n1 = noise.fractal(p, 0.9, 2.1, 3)
                n2 = noise.noise(p * 2.7)
                val = 0.65 * n1 + 0.35 * n2
                h_grid[y][x] = val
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
                 uv_scale=2.5, planar_dial=False, smooth=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        face.smooth = smooth
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if planar_dial:
                loop[uv_layer].uv = (co.x / 0.11 + 0.5, co.y / 0.11 + 0.5)
            elif az >= ax and az >= ay:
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


def _add_lathe(name, profile, segs, mat, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), planar_dial=False):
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
    return _finish_mesh(bm, name, mat, loc=loc, rot=rot, planar_dial=planar_dial)


def _add_stadium_lathe(name, straight_x, profile, segs_arc, mat):
    """Revolve (radius, z) profile around a stadium/racetrack footprint elongated along X."""
    bm = bmesh.new()
    pts_2d = []
    n_arc = segs_arc
    for i in range(n_arc + 1):
        a = -math.pi * 0.5 + math.pi * (i / n_arc)
        pts_2d.append((straight_x, math.cos(a), math.sin(a)))
    for i in range(n_arc + 1):
        a = math.pi * 0.5 + math.pi * (i / n_arc)
        pts_2d.append((-straight_x, math.cos(a), math.sin(a)))
    rings = []
    for r, z in profile:
        if r <= 1e-5:
            rings.append([bm.verts.new((0.0, 0.0, z))])
        else:
            rings.append([bm.verts.new((ox + r * cx, r * cy, z)) for ox, cx, cy in pts_2d])
    m = len(pts_2d)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        if len(r0) == 1 and len(r1) > 1:
            for s in range(m):
                bm.faces.new((r0[0], r1[(s + 1) % m], r1[s]))
        elif len(r0) > 1 and len(r1) == 1:
            for s in range(m):
                bm.faces.new((r0[s], r0[(s + 1) % m], r1[0]))
        elif len(r0) > 1 and len(r1) > 1:
            for s in range(m):
                sn = (s + 1) % m
                bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
    return _finish_mesh(bm, name, mat)


def _add_tube(name, points, radii, segs, mat, closed=False):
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
        c1 = bm.verts.new(pts[-1])
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((c0, rings[0][sn], rings[0][s]))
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


def lettering(x,y,word,size,spacing=1):
    # Five-column engraved lettering. Origin at centre, +Y upward.
    alphabet = {'0':(14,17,19,21,25,17,14),'1':(4,12,4,4,4,4,14),
                '2':(14,17,1,2,4,8,31),'3':(30,1,1,14,1,1,30),
                '4':(2,6,10,18,31,2,2),'5':(31,16,16,30,1,1,30),
                '6':(14,16,16,30,17,17,14),'7':(31,1,2,4,4,8,8),
                '8':(14,17,17,14,17,17,14),'9':(14,17,17,15,1,1,14),
                'A':(14,17,17,31,17,17,17),'B':(30,17,17,30,17,17,30),
                'C':(15,16,16,16,16,16,15),'D':(30,17,17,17,17,17,30),
                'E':(31,16,16,30,16,16,31),'F':(31,16,16,30,16,16,16),
                'G':(15,16,16,23,17,17,15),'H':(17,17,17,31,17,17,17),
                'I':(31,4,4,4,4,4,31),'J':(7,2,2,2,2,18,12),
                'K':(17,18,20,24,20,18,17),'L':(16,16,16,16,16,16,31),
                'M':(17,27,21,21,17,17,17),'N':(17,17,25,21,19,17,17),
                'O':(14,17,17,17,17,17,14),'P':(30,17,17,30,16,16,16),
                'Q':(14,17,17,17,21,18,13),'R':(30,17,17,30,20,18,17),
                'S':(15,16,16,14,1,1,30),'T':(31,4,4,4,4,4,4),
                'U':(17,17,17,17,17,17,14),'V':(17,17,17,17,17,10,4),
                'W':(17,17,17,21,21,21,10),'X':(17,17,10,4,10,17,17),
                'Y':(17,17,10,4,4,4,4),'Z':(31,1,2,4,8,16,31),
                '.':(0,0,0,0,0,0,4),' ':(0,0,0,0,0,0,0)}
    i=floor(x/size+((5+spacing)*len(word)-spacing)*.5)
    j=floor(3.5-y/size)
    if not (0<=i<(5+spacing)*len(word) and 0<=j<7):
        return False
    k=i%(5+spacing)
    return k<5 and (alphabet[word[i//(5+spacing)]][j] & (16>>k))


def bars(u,v,a,b,c,n):
    x,y=u-.5,v-.5
    r=hypot(x,y)
    angle=atan2(x,y)
    fraction=.5+angle/4.79965
    c=(.966,.912,.801)
    ink=(.136,.077,.031)
    if .441<r<.448:c=ink
    if .36<r<.421 and 0<=fraction<=1:
        if fraction>.77:c=(.782,.148,.073)
        elif .403<fraction<.648:c=(.027,.367,.264)
    if .288<r<.403 and 0<=fraction<=1:
        i=round(fraction*40)
        if abs(fraction*40-i)<.13 and (i%5==0 or r>.336):c=ink
    for i,label in enumerate(('0','.5','1','1.5','2')):
        q=(i-2)*1.19991
        if lettering(x-.232*sin(q),y-.232*cos(q),label,.013):c=ink
    if lettering(x,y+.106,'BAR',.015):c=ink
    if abs(x)<.134 and .182<-y<.196:c=ink
    return c,.331+.031*n,.017*n



def build():
    chrome = _pbr_textures(
        "PolishedChrome", (0.86, 0.88, 0.90), roughness=.169, metallic=.975,
        grain_scale=18.0, grain_amp=0.04, normal_strength=0.25, coat=0.45, coat_rough=0.06, tex_sz=128,
    )
    brass = _pbr_textures(
        "AgedBrass", (0.82, 0.62, 0.22), roughness=0.22, metallic=0.92,
        grain_scale=16.0, grain_amp=0.07, streak_x=2.8, streak_y=0.7,
        normal_strength=0.42, coat=0.35, coat_rough=0.14, tex_sz=96,
    )
    gunmetal = _pbr_textures(
        "BluedGunmetal", (0.14, 0.16, 0.19), roughness=0.32, metallic=0.86,
        grain_scale=16.0, grain_amp=0.08, normal_strength=0.45, coat=0.25, coat_rough=0.18, tex_sz=96,
    )
    cast_iron = _pbr_textures(
        "CastIronBase", (.046,.057,.073), roughness=0.58, metallic=0.38,
        grain_scale=22.0, grain_amp=0.14, normal_strength=0.82, tex_sz=128,
    )
    walnut=finish('Oiled walnut',(.426,.221,.098),.328,sz=224,coat=.27,kind='wood')
    dial_mat=finish('Vitreous enamel manometer',(.96,.92,.83),.316,sz=290,coat=.42,paint=bars)
    sight_glass = _pbr_textures(
        "SightGlass", (0.16, 0.34, 0.36), roughness=0.10, metallic=0.12,
        grain_scale=8.0, grain_amp=0.05, normal_strength=0.20, coat=0.75, coat_rough=0.05, tex_sz=64,
    )

    # 1. Four rubber/gunmetal feet + stepped cast-iron plinth + brass trim molding
    for fx in (-0.21, 0.21):
        for fy in (-0.15, 0.15):
            _add_lathe(f"BaseFoot_{fx:.2f}_{fy:.2f}", [
                (0.0, 0.0), (0.042, 0.0), (0.040, 0.018), (0.030, 0.034), (0.0, 0.034),
            ], 24, gunmetal, loc=(fx, fy, 0.0))

    _add_stadium_lathe("CastIronPlinthBase", 0.155, [
        (0.0, 0.026), (0.205, 0.026), (0.212, 0.045), (0.215, 0.072),
        (0.205, 0.088), (0.190, 0.132), (0.175, 0.148), (0.0, 0.148),
    ], 18, cast_iron)
    _add_stadium_lathe("BaseBrassMolding", 0.155, [
        (0.206, 0.064), (0.223, 0.064), (0.223, 0.080), (0.210, 0.084), (0.204, 0.074),
    ], 18, brass)

    # 2. Chrome boiler + brass base flange + bolts + filler cap + walnut finial
    bx = -0.105
    _add_lathe("BoilerBaseFlange", [
        (0.0, 0.135), (0.176, 0.135), (0.176, 0.164), (0.164, 0.178), (0.0, 0.178),
    ], 40, brass, loc=(bx, 0.0, 0.0))
    for k, ang_deg in enumerate((45, 135, 225, 315)):
        ang = math.radians(ang_deg)
        _add_lathe(f"FlangeBolt_{ang_deg}", [
            (0.0, -0.011), (0.008, -0.011), (0.008, 0.011), (0.0, 0.011),
        ], 6, brass, loc=(bx + 0.165 * math.cos(ang), 0.165 * math.sin(ang), 0.158))

    _add_lathe("ChromeBoilerBody", [
        (0.0, 0.168), (0.158, 0.168), (.159,.54),(.158,.576),(.152,.61),
        (.143,.638),(.128,.668),(.11,.691),(.086,.712), (0.055, 0.728), (0.0, 0.728),
    ], 72, chrome, loc=(bx, 0.0, 0.0))

    _add_lathe("BoilerFillerCapBrass", [
        (0.0, 0.720), (0.072, 0.720), (0.072, 0.750), (0.056, 0.775), (0.042, 0.790), (0.0, 0.790),
    ], 36, brass, loc=(bx, 0.0, 0.0))
    for k in range(6):
        ang = k * math.pi / 3.0
        _add_bevel_box(
            f"CapRib_{k}", (0.014, 0.012, 0.024),
            loc=(bx + 0.068 * math.cos(ang), 0.068 * math.sin(ang), 0.738),
            rot=(0.0, 0.0, ang), bevel=0.003, segs=2, mat=brass,
        )
    _add_lathe("BoilerCapWalnutFinial", [
        (0.0, 0.782), (0.032, 0.782), (0.048, 0.804), (0.046, 0.824),
        (0.026, 0.836), (0.0, 0.836),
    ], 32, walnut, loc=(bx, 0.0, 0.0))

    # 3. Grouphead bridge, bell, piston rod, lever fulcrum tower, fork plates & walnut handle
    gx = 0.135
    _add_lathe("GroupBridgeFlange", [
        (0.0, -0.018), (0.068, -0.018), (0.068, 0.018), (0.0, 0.018),
    ], 28, brass, loc=(0.030, 0.0, 0.505), rot=(0.0, math.pi * 0.5, 0.0))
    _add_lathe("GroupBridgeNeck", [
        (0.0, -0.078), (0.058, -0.078), (0.058, 0.078), (0.0, 0.078),
    ], 28, chrome, loc=(0.035, 0.0, 0.505), rot=(0.0, math.pi * 0.5, 0.0))

    _add_lathe("ChromeGroupheadBell", [
        (0.0, 0.390), (0.078, 0.390), (0.098, 0.420), (0.088, 0.460),
        (0.084, 0.585), (0.092, 0.625), (0.078, 0.648), (0.0, 0.648),
    ], 52, chrome, loc=(gx, 0.0, 0.0))
    _add_lathe("GroupBrassCollarTop", [
        (0.0, 0.604), (0.084, 0.604), (0.084, 0.630), (0.0, 0.630),
    ], 36, brass, loc=(gx, 0.0, 0.0))
    _add_lathe("GroupPistonRod", [
        (0.0, -0.078), (0.016, -0.078), (0.016, 0.078), (0.0, 0.078),
    ], 20, chrome, loc=(gx, 0.0, 0.705))
    _add_bevel_box("PistonClevisHead", (0.044, 0.052, 0.038), loc=(gx, 0.0, 0.775), bevel=0.004, segs=2, mat=gunmetal)
    _add_bevel_box("LeverFulcrumTower", (0.034, 0.044, 0.144), loc=(gx + 0.048, 0.0, 0.710), bevel=0.004, segs=2, mat=chrome)
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        _add_bevel_box(f"LeverForkPlate_{side}", (0.116, 0.012, 0.036), loc=(gx + 0.024, sgn * 0.022, 0.775), bevel=0.003, segs=2, mat=gunmetal)
    for p_idx, px in enumerate((gx, gx + 0.048)):
        _add_lathe(f"LeverBrassPin_{p_idx}", [
            (0.0, -0.038), (0.012, -0.038), (0.012, 0.038), (0.0, 0.038),
        ], 18, brass, loc=(px, 0.0, 0.775), rot=(math.pi * 0.5, 0.0, 0.0))

    lever_pts = [
        (gx + 0.065, 0.0, 0.768),
        (gx + 0.010, 0.0, 0.815),
        (gx - 0.070, 0.0, 0.865),
        (gx - 0.155, 0.0, 0.892),
        (gx - 0.240, 0.0, 0.902),
    ]
    _add_tube("ChromePullLeverArm", lever_pts, [0.016, 0.015, 0.014, 0.013, 0.012], 20, chrome)
    h_ang = math.radians(-82.0)  # +Z tilts toward -X and +Z (+14 deg up)
    _add_lathe("LeverHandleBrassFerrule", [
        (0.0, -0.014), (0.023, -0.014), (0.023, 0.014), (0.0, 0.014),
    ], 20, brass, loc=(gx - 0.245, 0.0, 0.902), rot=(0.0, h_ang, 0.0))
    _add_lathe("LeverWalnutHandle", [
        (0.,0.),(.022,0),(.024,.015),(.035,.065),(.037,.094),(.036,.155),(.032,.19),(.024,.216),(0.,.222),
    ], 24, walnut, loc=(gx - 0.250, 0.0, 0.903), rot=(0.0, h_ang, 0.0))
    p_x = (gx - 0.250) + 0.220 * math.sin(h_ang)
    p_z = 0.903 + 0.220 * math.cos(h_ang)
    _add_lathe("LeverBrassPommel", [
        (0.0, -0.008), (0.024, -0.008), (0.020, 0.008), (0.0, 0.014),
    ], 20, brass, loc=(p_x, 0.0, p_z), rot=(0.0, h_ang, 0.0))

    # 4. Portafilter basket, spouts & walnut handle
    _add_lathe("PortafilterBasket", [
        (0.0, 0.312), (0.076, 0.312), (0.090, 0.355), (0.088, 0.398), (0.0, 0.398),
    ], 52, chrome, loc=(gx, 0.0, 0.0))
    _add_lathe("PortafilterSpoutHub", [
        (0.0, -0.017), (0.026, -0.017), (0.026, 0.017), (0.0, 0.017),
    ], 20, chrome, loc=(gx, 0.0, 0.300))
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        _add_tube(f"EspressoSpout_{side}", [
            (gx, sgn * 0.012, 0.296),
            (gx + 0.004, sgn * 0.034, 0.285),
            (gx + 0.008, sgn * 0.052, 0.256),
        ], [0.010, 0.008, 0.007], 16, chrome)

    _add_lathe("PortafilterStem", [
        (0.0, -0.036), (0.019, -0.036), (0.019, 0.036), (0.0, 0.036),
    ], 20, chrome, loc=(gx + 0.105, 0.0, 0.358), rot=(0.0, math.pi * 0.5, 0.0))
    _add_lathe("PortafilterBrassFerrule", [
        (0.0, -0.014), (0.025, -0.014), (0.025, 0.014), (0.0, 0.014),
    ], 20, brass, loc=(gx + 0.145, 0.0, 0.358), rot=(0.0, math.pi * 0.5, 0.0))
    _add_lathe("PortafilterWalnutHandle", [
        (0.,0.),(.022,0),(.022,.018),(.03,.073),(.034,.112),(.034,.182),(.029,.218),(.024,.244),(0.,.244),
    ], 24, walnut, loc=(gx + 0.155, 0.0, 0.358), rot=(0.0, math.pi * 0.55, 0.0))
    _add_lathe("PortafilterBrassEndcap", [
        (0.0, -0.008), (0.024, -0.008), (0.018, 0.008), (0.0, 0.012),
    ], 20, brass, loc=(gx + 0.398, 0.0, 0.320), rot=(0.0, math.pi * 0.55, 0.0))

    # 6. Steam valve, knob, wand & nozzle on +Y side
    _add_lathe("SteamValveTurret", [
        (0.0, -0.035), (0.028, -0.035), (0.026, 0.020), (0.020, 0.048), (0.0, 0.048),
    ], 24, brass, loc=(bx + 0.030, 0.155, 0.640), rot=(-math.pi * 0.35, 0.0, 0.0))
    _add_lathe("SteamValveWalnutKnob", [
        (0.0, -0.016), (0.032, -0.016), (0.036, 0.002), (0.028, 0.016), (0.0, 0.016),
    ], 24, walnut, loc=(bx + 0.030, 0.195, 0.665), rot=(-math.pi * 0.35, 0.0, 0.0))
    _add_lathe("SteamKnobBrassCap", [
        (0.0, -0.004), (0.015, -0.004), (0.015, 0.004), (0.0, 0.004),
    ], 18, brass, loc=(bx + 0.030, 0.210, 0.675), rot=(-math.pi * 0.35, 0.0, 0.0))

    wand_pts = [
        (bx + 0.030, 0.165, 0.625),
        (bx + 0.055, 0.205, 0.560),
        (bx + 0.085, 0.215, 0.450),
        (bx + 0.145, 0.200, 0.320),
        (bx + 0.180, 0.190, 0.265),
    ]
    _add_tube("ChromeSteamWand", wand_pts, 0.009, 18, chrome)
    _add_lathe("SteamWandGripSleeve", [
        (0.0, -0.058), (0.015, -0.058), (0.015, 0.058), (0.0, 0.058),
    ], 20, gunmetal, loc=(bx + 0.068, 0.209, 0.515), rot=(.103,-.27,0.))
    _add_lathe("SteamTipNozzle", [
        (0.0, -0.018), (0.015, -0.018), (0.012, 0.008), (0.007, 0.016), (0.0, 0.016),
    ], 18, brass, loc=(bx + 0.182, 0.188, 0.258), rot=(0.2, -0.4, 0.0))

    # 7. Sight glass on -Y side of boiler
    sg_y = -0.172
    _add_lathe("SightElbow_Bot", [(0.0, -0.024), (0.018, -0.024), (0.018, 0.024), (0.0, 0.024)], 18, brass, loc=(bx, sg_y + 0.015, 0.240), rot=(math.pi * 0.5, 0.0, 0.0))
    _add_lathe("SightElbow_Top", [(0.0, -0.024), (0.018, -0.024), (0.018, 0.024), (0.0, 0.024)], 18, brass, loc=(bx, sg_y + 0.015, 0.550), rot=(math.pi * 0.5, 0.0, 0.0))
    _add_lathe("SightHexNut_Bot", [(0.0, -0.020), (0.022, -0.020), (0.022, 0.020), (0.0, 0.020)], 6, brass, loc=(bx, sg_y, 0.258))
    _add_lathe("SightHexNut_Top", [(0.0, -0.020), (0.022, -0.020), (0.022, 0.020), (0.0, 0.020)], 6, brass, loc=(bx, sg_y, 0.532))
    _add_lathe("SightGlassTube", [(0.0, -0.142), (0.013, -0.142), (0.013, 0.142), (0.0, 0.142)], 16, sight_glass, loc=(bx, sg_y, 0.395))
    for rx in (-0.019, 0.019):
        _add_lathe(f"SightGuardRod_{rx:+.3f}", [(0.0, -0.145), (0.004, -0.145), (0.004, 0.145), (0.0, 0.145)], 10, chrome, loc=(bx + rx, sg_y, 0.395))

    # 8. Slatted drip tray + power toggle switch
    _add_bevel_box("DripTrayBezel", (0.246, 0.284, 0.022), loc=(0.155, 0.0, 0.146), bevel=0.005, segs=2, mat=chrome)
    _add_bevel_box("DripTrayBasinDark", (0.216, 0.252, 0.014), loc=(0.155, 0.0, 0.154), bevel=0.002, segs=1, mat=gunmetal)
    for k in range(9):
        sy = -0.104 + k * 0.026
        _add_bevel_box(f"DripGrilleSlat_{k}", (0.222, 0.014, 0.012), loc=(0.155, sy, 0.162), bevel=0.003, segs=2, mat=chrome)

    _add_bevel_box("PowerSwitchHousing", (0.030, 0.054, 0.042), loc=(-0.345, -0.055, 0.105), bevel=0.004, segs=2, mat=gunmetal)
    _add_lathe("BrassToggleGuard", [(0.0, -0.008), (0.014, -0.008), (0.014, 0.008), (0.0, 0.008)], 18, brass, loc=(-0.362, -0.055, 0.105), rot=(0.0, math.pi * 0.5, 0.0))
    _add_lathe("ToggleLever", [(0.0, -0.014), (0.007, -0.014), (0.005, 0.014), (0.0, 0.014)], 14, chrome, loc=(-0.372, -0.055, 0.105), rot=(0.0, math.pi * 0.38, 0.0))


    GEO.clear()
    group('Manometer - enamel face, rolled bezel and needle')
    v=V((.528,.849,0)).normalized()
    u=Z.cross(v)
    centre=V((bx+.123,.158,.718))
    axle(brass,centre-.106*v-.078*Z,centre-.02*v-.018*Z,.014,18,.003)
    turn(brass,centre,[(.06,-.037),(.078,-.023),(.083,-.016),(.083,.018),(.079,.027),(.07,.029),(.066,.021),(.066,-.008)],48,v)
    halo(chrome,centre+.026*v,.073,.0041,48,v)
    drum(gunmetal,centre+.009*v,.068,.017,48,v)
    turn(dial_mat,centre,[(.065,.016),(.065,.019)],48,v,planar=lambda p:(.5+(p-centre).dot(u)/.136,.5+(p-centre).z/.136))
    q=centre+.022*v
    w=.42*u+.908*Z
    beam(cast_iron,q-.016*w,q+.046*w,.004,.005)
    drum(brass,q,.008,.012,18,v,.002)
    # Centre pin fixes a real lever and enamel is recessed under the bezel.
    group('Boiler - rolled shoulder, cap seals and level scale')
    for r,h,t in ((.159,.201,.005),(.158,.559,.004),(.158,.568,.004),(.078,.72,.007)):
        halo(brass if h!=.559 else gunmetal,(bx,0,h),r,t,60,Z)
    for i in range(13):
        h=.295+i*.0166
        box(brass,(bx,sg_y-.013,h),(.041 if i%3==0 else .017,.0034,.0022))
    for z in (.278,.509):
        drum(chrome,(bx,sg_y,z),.022,.012,24,Z,.003)
    group('Grouphead - bayonet lugs and sprung collar')
    for i,(z,r,t) in enumerate(((.332,.085,.005),(.351,.09,.004),(.383,.089,.004),(.397,.085,.004),(.427,.096,.004),(.471,.087,.003),(.482,.087,.003),(.61,.091,.005),(.626,.093,.005),(.648,.043,.006))):
        halo((gunmetal,brass,chrome)[i%3],(gx,0,z),r,t,40,Z,6)
    for i in range(3):
        a=i*TAU/3
        box(gunmetal,V((gx,0,.402))+.082*radial(a),(.028,.031,.023),.004,Matrix.Rotation(a-.11,3,'Z'))
    for side in (-1,1):
        for x in (gx,gx+.048):
            drum(chrome,(x,.035*side,.775),.016,.01,20,Y,.002)
            drum(cast_iron,(x,.041*side,.775),.008,.006,6,Y)
        drum(gunmetal,(gx+.008,side*.051,.256),.005,.009,14,(0,.47*side,-.883))
    for z,r in ((.65,.041),(.657,.036),(.667,.026),(.704,.018)):
        drum(brass,(gx,0,z),r,.012,24,Z,.003)
    group('Grip - brass compression bands')
    for p,axis in ((V((gx-.25,0,.903)),V((sin(h_ang),0,cos(h_ang)))),(V((gx+.155,0,.358)),V((sin(.55*pi),0,cos(.55*pi))))):
        for j in range(2):
            halo(brass,p+axis*(.024+.008*j),.024+.001*j,.0028,24,axis,5)
    group('Steam tap - hobbed rim and seal')
    axis=V((0,.891,.454))
    p=V((bx+.03,.195,.665))
    for j in range(10):
        a=TAU*j/10
        q=p+(.033*cos(a))*X+.033*sin(a)*axis.cross(X)
        drum(walnut,q,.005,.022,8,axis)
    for i in range(5):
        c=V((bx+.068,.209,.515))+.018*(i-2)*V((-.266,-.102,.958))
        halo(chrome,c,.015,.0022,18,(-.266,-.102,.958),5)
    group('Tray - slotted brass retainers')
    for x in (.074,.259):
        for y in (-.131,.131):
            drum(brass,(x,y,.157),.008,.007,12,Z,.0015)
            box(gunmetal,(x,y,.161),(.01,.002,.0016))
    assemble()
    _ground_scene()
