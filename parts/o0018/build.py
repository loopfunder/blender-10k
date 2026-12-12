"""Deterministic Blender 5.3.0 builder for o0018: Stand Mixer with Steel Bowl."""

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


def _finish_mesh(bm, name, mat, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), uv_scale=2.0, smooth=True):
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


def _add_tube(name, points, radii, segs, mat, sx=1.0, sy=1.0):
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
        rings.append([bm.verts.new(p + (u * (math.cos(2.0 * math.pi * s / segs) * sx) + v * (math.sin(2.0 * math.pi * s / segs) * sy)) * rad) for s in range(segs)])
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


def speedcard(u,v,a,b,c,n):
    x,y=u-.5,v-.5
    ink=(.88,.851,.731)
    color=(.083,.095,.104)
    # Unwrap into the inset steel speed card.
    if abs(y)>.409 or abs(x)>.473:color=ink
    for k,t in enumerate(('0','1','2','4','6','8','10')):
        d=x+.379-k*.124
        if abs(d)<.0034 and -.382<y<-.143:color=ink
        if lettering(d,(y-.124)*.142,t,.008):color=ink
    return color,.342+.051*n,.035*n



def build():
    enamel = _pbr_textures(
        "EnamelCrimson", (.712,.052,.081), roughness=0.18, metallic=0.04,
        grain_scale=12.0, grain_amp=0.05, normal_strength=0.22, coat=.587, coat_rough=.134, tex_sz=64,
    )
    steel = _pbr_textures(
        "BrushedMixingBowl", (0.78, 0.80, 0.82), roughness=0.22, metallic=0.95,
        grain_scale=18.0, grain_amp=0.06, streak_x=3.0, streak_y=0.6, normal_strength=0.35, coat=0.25, coat_rough=0.12, tex_sz=64,
    )
    chrome = _pbr_textures(
        "PolishedChrome", (0.86, 0.88, 0.90), roughness=.167, metallic=.964,
        grain_scale=16.0, grain_amp=0.03, normal_strength=0.18, coat=0.35, coat_rough=0.06, tex_sz=64,
    )
    rubber = _pbr_textures(
        "MatteRubberFoot", (0.08, 0.08, 0.09), roughness=0.86, metallic=0.0,
        grain_scale=24.0, grain_amp=0.08, normal_strength=0.45, tex_sz=64,
    )

    bx = 0.16
    for idx, (fx, fy) in enumerate([(-0.32, -0.20), (-0.32, 0.20), (0.28, -0.22), (0.28, 0.22)]):
        _add_lathe(f"RubberFoot_{idx}", [
            (0.0, 0.0), (0.048, 0.0), (0.052, 0.025), (0.046, 0.048), (0.0, 0.048),
        ], 28, rubber, loc=(fx, fy, 0.0))

    _add_lathe("BowlLockingPlate", [
        (0.0, 0.125), (0.195, 0.125), (0.202, 0.145), (0.188, 0.165), (0.0, 0.165),
    ], 48, steel, loc=(bx, 0.0, 0.0))

    pedestal_pts = [
        (-0.28, 0.0, 0.11),
        (-0.30, 0.0, 0.26),
        (-0.28, 0.0, 0.44),
        (-0.23, 0.0, 0.62),
        (-.218,0,.724),
    ]
    pedestal_rads = [0.165, 0.148, 0.135, 0.116, 0.099]
    _add_tube("MixerPedestalNeck", pedestal_pts, pedestal_rads, 36, enamel, sx=1.15, sy=0.95)

    _add_lathe("AttachmentHubBoss", [
        (0.0, -0.02), (0.072, -0.02), (0.075, 0.03), (0.068, 0.055), (0.0, 0.055),
    ], 32, chrome, loc=(0.355, 0.0, 0.785), rot=(0.0, math.pi * 0.5, 0.0))

    _add_tube("SpeedLever", [
        (-0.08, -0.15, 0.82), (-0.08, -0.22, 0.82), (0.02, -0.24, 0.82),
    ], 0.013, 16, chrome)
    _add_sphere("SpeedKnob", 0.026, 20, 14, loc=(0.02, -0.24, 0.82), mat=rubber)

    _add_tube("TiltLockLever", [
        (-0.20, 0.12, 0.64), (-0.20, 0.19, 0.64),
    ], 0.011, 14, chrome)
    _add_sphere("TiltLockKnob", 0.022, 18, 12, loc=(-0.20, 0.195, 0.64), mat=rubber)

    _add_lathe("StainlessMixingBowl", [
        (0.0, 0.152), (0.175, 0.152), (0.210, 0.190), (0.255, 0.300),
        (0.285, 0.450), (.302,.575),(.316,.59),(.317,.596),(.308,.602),(.296,.596),
        (0.282, 0.560), (0.250, 0.410), (0.192, 0.215), (0.155, 0.176), (0.0, 0.174),
    ], 64, steel, loc=(bx, 0.0, 0.0))

    handle_pts=[
        (bx, 0.285, 0.52),
        (bx, 0.375, 0.51),
        (bx, 0.390, 0.41),
        (bx, 0.365, 0.32),
        (bx, 0.250, 0.31),
    ]

    _add_lathe("PlanetaryGearCollar", [
        (0.0, 0.620), (0.068, 0.620), (0.072, 0.680), (0.065, 0.720), (0.0, 0.720),
    ], 36, chrome, loc=(bx, 0.0, 0.0))

    _add_lathe("WhiskStemHub", [
        (0.0, 0.510), (0.026, 0.510), (0.032, 0.560), (0.022, 0.640), (0.0, 0.640),
    ], 28, chrome, loc=(bx, 0.0, 0.0))


    GEO.clear()
    group('Base - elliptical enamel platform')
    rows=[]
    for k,z in ((.9,.033),(.972,.036),(1.,.047),(1.,.106),(.991,.12),(.959,.131),(.924,.135)):
        row=[]
        for j in range(64):
            a=TAU*j/64
            x=cos(a)
            y=sin(a)
            row.append(V((-.005+k*.44*x/max(.00001,abs(x))**.452,k*(.291+.0185*x)*y/max(.00001,abs(y))**.399,z)))
        rows.append(row)
    loft(enamel,rows)
    group('Column - locking tilt pin and washer')
    drum(enamel,(-.227,0,.683),.077,.301,28,Y,.008)
    for sign in (-1,1):
        drum(steel,(-.227,.151*sign,.683),.049,.02,27,Y,.004)
        drum(rubber,(-.227,.16*sign,.683),.035,.008,24,Y)
        drum(chrome,(-.227,.164*sign,.683),.028,.012,24,Y,.003)
        box(rubber,(-.227,.17*sign,.683),(.036,.002,.005))
    group('Bowl - returned edge, architectural strap and rivets')
    halo(chrome,(bx,0,.597),.311,.0065,64,Z,6)
    halo(rubber,(bx,0,.157),.195,.006,48,Z,5)
    # Continuous band handle, with the spine swept in the YZ plane.
    rows=[]
    path=[V((0,y,z)) for x,y,z in handle_pts]
    for i in range(4):
        p,q=path[i],path[i+1]
        u=(q-path[max(i-1,0)])*.5
        v=(path[min(i+2,4)]-p)*.5
        for j in range(6):
            t=j/6
            centre=p+(q-p)*t*t*(3-2*t)+t*(1-t)*((1-t)*u-t*v)
            tangent=((q-p)*6*t*(1-t)+u*(1-4*t+3*t*t)+v*(3*t*t-2*t)).normalized()
            rows.append([centre+X*bx+.031*X*cos(TAU*k/12)+tangent.cross(X)*.012*sin(TAU*k/12) for k in range(12)])
    loft(steel,rows)
    for y,z in ((.292,.52),(.258,.314)):
        oval(steel,(bx,y,z),(.055,.019,.031),14,6)
        for sign in (-1,1):
            drum(chrome,(bx+sign*.035,y+.014,z),.009,.011,12,Y,.003)
    group('Motor - spun enamel shell')
    # Elliptical crown running into the flat accessory boss on the nose.
    sections=[(-.419,.079,.087),(-.414,.101,.112),(-.396,.127,.141),(-.361,.143,.159),(-.32,.153,.17),(-.245,.158,.174),(-.107,.166,.18),(.048,.165,.179),(.17,.161,.176),(.266,.151,.168),(.321,.137,.148),(.354,.113,.12),(.367,.091,.093)]
    rows=[]
    for x,y,z in sections:
        rows.append([V((x,y*cos(TAU*j/48),.82+z*sin(TAU*j/48))) for j in range(48)])
    loft(enamel,rows)
    group('Motor - inset trim and cooling fins')
    for sign in (-1,1):
        rows=[]
        for x,y,z in sections[1:-1]:
            anchor=V((x,sign*y,.816))
            rows.append([anchor+V((0,sign*w,h)) for w,h in ((-.011,-.037),(.002,-.037),(.006,-.034),(.006,.034),(.002,.037),(-.011,.037))][::sign])
        loft(chrome,rows)
        for i in range(6):
            x=-.355+.017*i
            y=.149+(x+.355)*.108
            for signz in (-1,1):
                p=V((x,sign*(y-.012),.82+signz*.059))
                q=p+V((.002,-sign*.018,signz*.041))
                beam(rubber,p,q,.008,.008,.002)
    drum(rubber,(-.418,0,.82),.079,.014,32,X,.003)
    for j in range(-3,4):
        box(steel,(-.425,0,.82+j*.018),(.007,.135-.008*abs(j),.008),.002)
    group('Motor - indicator and speed card')
    card=finish('Enamel speed card',(.1,.12,.14),.32,sz=328,paint=speedcard)
    rows=[]
    for y in (-.161,-.178):
        rows.append([V((-.06+x,y,.826+z)) for x,z in ((-.171,-.032),(.171,-.032),(.174,-.029),(.174,.029),(.171,.032),(-.171,.032),(-.174,.029),(-.174,-.029))])
    loft(card,rows,planar=lambda p:(.5+(p.x+.06)/.348,.5+(p.z-.826)/.064))
    for x in (-.218,.1):
        drum(chrome,(x,-.179,.826),.0045,.006,12,Y)
    box(rubber,(-.06,-.172,.795),(.318,.025,.012),.004)
    group('Motor - accessory hub and lock screw')
    drum(chrome,(.36,0,.785),.089,.026,48,X,.005)
    drum(rubber,(.41,0,.785),.064,.009,40,X)
    drum(steel,(.419,0,.785),.059,.015,40,X,.004)
    halo(chrome,(.424,0,.785),.047,.004,32,X)
    drum(chrome,(.368,0,.886),.013,.051,16)
    drum(steel,(.368,0,.916),.026,.029,20,Z,.004)
    for i in range(10):
        drum(chrome,V((.368,0,.916))+.024*radial(TAU*i/10),.004,.02,7)
    group('Motor - planetary mounting flange')
    drum(steel,(bx,0,.679),.118,.056,40,Z,.013)
    for z,r in ((.651,.104),(.623,.069),(.589,.03),(.537,.029)):
        halo(rubber if z==.651 or z==.589 else chrome,(bx,0,z),r,.005,32,Z,5)
    group('Motor - wire balloon whisk')
    for i in range(8):
        a=i*TAU/16
        line=[]
        for j in range(31):
            t=j*pi/30
            w=.119*sin(2*t)+.019*cos(t)
            h=.53-(.33-.004*i)*sin(t)**1.24
            line.append(V((bx,0,h))+w*radial(a+.142*sin(t)))
        cable(chrome,line,.0045,7)
    assemble()

    # Show the actual tilt mechanism in its open detent. Move the hub,
    # speed lever, agitator and trim together about the transverse pin.
    pivot=V((-.227,0,.683))
    rot=Matrix.Rotation(-.332,3,'Y')
    for obj in bpy.context.scene.objects:
        if obj.name.startswith(('Motor -','Speed','Attachment','Planetary','Whisk')):
            obj.location=pivot+rot@(obj.location-pivot)
            obj.rotation_euler=(rot@obj.rotation_euler.to_matrix()).to_euler()
    _ground_scene()
