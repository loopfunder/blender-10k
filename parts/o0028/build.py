"""Kestrel Workshop builder for o0028: Analog Pocket Compass (CC0-1.0).

A hinged brushed-brass pocket compass shown at museum display scale (about
0.5 m across): rounded case, graduated bezel ring with enamel-inlaid ticks,
dark enamel dial with brass markers, a jewel-capped pivot carrying a
suspended diamond needle (red north half, blued steel south half), glass
crystal, three-knuckle hinge with the lid standing open behind the case and
a sighting slot and wire, and a thumb sighting loop on the front lug.
Textures are generated procedurally in code with mathutils.noise.
"""

import math
import bmesh
import bpy
from mathutils import Matrix, Vector, noise

TEX = 160


def make_material(name, rgb, rough, metal, grain=10.0, amp=0.08, streak=(1.0, 1.0), nstr=0.5, alpha=1.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    alb = bpy.data.images.new(name + "_albedo", width=TEX, height=TEX, alpha=False)
    orm = bpy.data.images.new(name + "_orm", width=TEX, height=TEX, alpha=False)
    orm.colorspace_settings.name = "Non-Color"
    nrm = bpy.data.images.new(name + "_normal", width=TEX, height=TEX, alpha=False)
    nrm.colorspace_settings.name = "Non-Color"
    seed = sum(ord(c) * (i + 3) for i, c in enumerate(name)) * 0.0731
    h = [[0.0] * TEX for _ in range(TEX)]
    a_px = [0.0] * (TEX * TEX * 4)
    o_px = [0.0] * (TEX * TEX * 4)
    n_px = [0.0] * (TEX * TEX * 4)
    for y in range(TEX):
        for x in range(TEX):
            u = x / TEX
            v = y / TEX
            p = Vector((math.cos(u * 2 * math.pi) * grain * streak[0] * 0.3 + seed,
                        math.sin(u * 2 * math.pi) * grain * streak[0] * 0.3,
                        v * grain * streak[1] + seed * 0.5))
            val = 0.7 * noise.fractal(p, 0.8, 2.0, 4) + 0.3 * noise.noise(p * 3.1)
            h[y][x] = val
            grime = max(0.0, -val) * .054
            shade = 1.0 + val * amp * .715 - grime
            i = (y * TEX + x) * 4
            for c in range(3):
                a_px[i + c] = max(0.0, min(1.0, rgb[c] * shade))
            a_px[i + 3] = 1.0
            o_px[i] = 1.0
            o_px[i + 1] = max(0.04, min(0.98, rough + val * 0.10 + grime * 0.3))
            o_px[i + 2] = metal
            o_px[i + 3] = 1.0
    for y in range(TEX):
        for x in range(TEX):
            dx = (h[y][(x + 1) % TEX] - h[y][(x - 1) % TEX]) * 1.6
            dy = (h[(y + 1) % TEX][x] - h[(y - 1) % TEX][x]) * 1.6
            nv = Vector((-dx, -dy, 1.0)).normalized()
            i = (y * TEX + x) * 4
            n_px[i] = 0.5 + 0.5 * nv.x
            n_px[i + 1] = 0.5 + 0.5 * nv.y
            n_px[i + 2] = 0.5 + 0.5 * nv.z
            n_px[i + 3] = 1.0
    alb.pixels.foreach_set(a_px)
    orm.pixels.foreach_set(o_px)
    nrm.pixels.foreach_set(n_px)
    ta = nt.nodes.new("ShaderNodeTexImage")
    ta.image = alb
    nt.links.new(ta.outputs["Color"], bsdf.inputs["Base Color"])
    to = nt.nodes.new("ShaderNodeTexImage")
    to.image = orm
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(to.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = nrm
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = nstr*.088
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.surface_render_method='BLENDED'
    return mat


def complete_mesh(bm, name, mat, matrix=None, smooth=True, uv=4.0):
    if matrix is not None:
        bmesh.ops.transform(bm, matrix=matrix, verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uvl = bm.loops.layers.uv.verify()
    for f in bm.faces:
        f.smooth = smooth
        n = f.normal
        for lp in f.loops:
            co = lp.vert.co
            if abs(n.z) >= abs(n.x) and abs(n.z) >= abs(n.y):
                lp[uvl].uv = (co.x * uv, co.y * uv)
            elif abs(n.x) >= abs(n.y):
                lp[uvl].uv = (co.y * uv, co.z * uv)
            else:
                lp[uvl].uv = (co.x * uv, co.z * uv)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat)
    return ob


def lathe(name, prof, mat, segs=48, matrix=None, smooth=True):
    bm = bmesh.new()
    rings = []
    for r, z in prof:
        rings.append([bm.verts.new((r * math.cos(2 * math.pi * k / segs), r * math.sin(2 * math.pi * k / segs), z)) for k in range(segs)])
    for a, b in zip(rings[:-1], rings[1:]):
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((a[k], a[kn], b[kn], b[k]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    return complete_mesh(bm, name, mat, matrix, smooth)


def block(name, center, size, mat, rot=0.0, bevel=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
    return complete_mesh(bm, name, mat, Matrix.Translation(Vector(center)) @ Matrix.Rotation(rot, 4, "Z"), smooth=False)


def cyl(name, p0, p1, r, mat, segs=16):
    p0 = Vector(p0)
    d = Vector(p1) - p0
    q = Vector((0.0, 0.0, 1.0)).rotation_difference(d.normalized())
    m = Matrix.Translation(p0) @ q.to_matrix().to_4x4()
    return lathe(name, [(0.0, 0.0), (r, 0.0), (r, d.length), (0.0, d.length)], mat, segs, m)


def ring(name, center, big, small, mat, rot, segs=40, sides=12):
    bm = bmesh.new()
    rs = []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        rs.append([bm.verts.new(((big + small * math.cos(2 * math.pi * j / sides)) * math.cos(a),
                                 (big + small * math.cos(2 * math.pi * j / sides)) * math.sin(a),
                                 small * math.sin(2 * math.pi * j / sides))) for j in range(sides)])
    for i in range(segs):
        A = rs[i]
        B = rs[(i + 1) % segs]
        for j in range(sides):
            jn = (j + 1) % sides
            bm.faces.new((A[j], B[j], B[jn], A[jn]))
    return complete_mesh(bm, name, mat, Matrix.Translation(Vector(center)) @ rot)


def needle_half(name, tip, mat, matrix):
    bm = bmesh.new()
    t = bm.verts.new((tip, 0.0, 0.0))
    s1 = bm.verts.new((0.0, 0.02, 0.0))
    s2 = bm.verts.new((0.0, -0.02, 0.0))
    up = bm.verts.new((0.0, 0.0, 0.007))
    dn = bm.verts.new((0.0, 0.0, -0.004))
    bm.faces.new((t, s1, up))
    bm.faces.new((t, up, s2))
    bm.faces.new((t, dn, s1))
    bm.faces.new((t, s2, dn))
    bm.faces.new((s1, dn, s2, up))
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=2, use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    return complete_mesh(bm, name, mat, matrix, smooth=False)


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


def halo(m,c,r,t,n=32,axis=Z,seg=6):
    turn(m,c,[(r+t*cos(TAU*i/seg),t*sin(TAU*i/seg)) for i in range(seg)],n,axis,True)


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


def mix(rgb,f):
    return tuple(x*f for x in rgb)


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


def rose(u,v,a,b,c,n):
    x,y=u-.5,v-.5
    theta=atan2(x,y)
    r=hypot(x,y)
    cream=(.977,.899,.697)
    brass=(.799,.538,.227)
    navy=(.031,.081,.107)
    color=navy
    if .443<r<.447 or .396<r<.401 or .207<r<.211 or .084<r<.091:
        color=brass
    if .402<r<.44 and abs(sin(90*theta))<.224 and (r>.424 or abs(sin(18*theta))<.044):
        color=cream
    for i,d in enumerate(('N','E','S','W')):
        q=i*pi/2.
        if lettering(x-.288*sin(q),y-.288*cos(q),d,.012):
            color=cream if i else (.944,.217,.073)
    if r<.27:
        seg=theta*8/pi
        k=round(seg)
        reach=.244 if k%4==0 else .199 if k%2==0 else .156
        if r<reach*(1-1.74*abs(seg-k)):
            color=cream if seg<k else brass
    if .262<r<.375:
        i=round(theta*12/pi)
        if not i%2 and i%6:
            q=i*pi/12
            a1=x*cos(q)-y*sin(q)
            b1=x*sin(q)+y*cos(q)-.331
            if lettering(a1,b1,str((i*15)%360),.0061):
                color=cream
    return mix(color,1+.065*a+.046*n),.318+.037*b,.024*n


def engraving(u,v,a,b,c,n):
    x,y=u-.5,v-.5
    r=hypot(x,y)
    angle=atan2(y,x)
    t=.872+.113*a+.073*b+.029*n+.015*sin(392*r)
    if .45<r<.453 or .427<r<.434 or .414<r<.417:t*=.427
    if .082<r<.39:
        # A shallow, chased sunburst surrounds the sighting wire.
        if abs(sin(32*angle))<.116 and r<.354+.039*cos(32*angle):t*=.34
        if abs(sin(16*angle))<.123 and r<.381:t*=.61
    if .374<r<.403 and cos(32*angle)>.969:t*=.38
    return (.924*t,.696*t,.363*t),.329+.061*b,.168*t



def build():
    brass = make_material("brushed_brass", (0.762, 0.547, 0.273), 0.34, 1.0, grain=40.0, amp=0.025, streak=(1.0, 0.15), nstr=0.12)
    enamel = make_material("dark_dial_enamel", (0.05, 0.06, 0.065), 0.38, 0.0, grain=6.0, amp=0.05)
    red = make_material("north_red_enamel", (.84,.08,.044), 0.35, 0.0, grain=8.0, amp=0.06)
    steel = make_material("blued_steel", (.455,.562,.718), 0.24, 1.0, grain=18.0, amp=0.05, streak=(2.0, 0.5))
    glass = make_material("crystal_glass", (0.30, 0.34, 0.35), 0.03, 0.0, grain=3.0, amp=0.01, nstr=0.02, alpha=.165)

    # rounded case shell, closed floor at the dial seat
    lathe("case", [(0.0, 0.0), (0.205, 0.0), (0.228, 0.005), (0.240, 0.018), (0.244, 0.040), (0.240, 0.062),
                   (0.232, 0.070), (0.212, 0.070), (0.206, 0.064), (0.206, 0.050), (0.0, 0.050)], brass)
    # graduated bezel ring (closed loop profile)
    lathe("bezel_ring", [(0.205, 0.066), (0.236, 0.066), (0.249, 0.071), (0.252, 0.078), (0.245, 0.086),
                         (0.226, 0.088), (0.205, 0.086), (0.205, 0.066)], brass, segs=64)
    for k in range(72):
        a = 2 * math.pi * k / 72
        long_tick = (k % 6 == 0)
        L = 0.016 if long_tick else 0.009
        r0 = 0.239 - L / 2
        block("bezel_tick_%d" % k, (r0 * math.cos(a), r0 * math.sin(a), 0.0875), (L, 0.0022 if not long_tick else 0.0034, 0.0035), enamel, rot=a)
    # dial plate and brass markers
    for k in range(36):
        a = 2 * math.pi * k / 36
        L = 0.03 if k % 9 == 0 else 0.014
        r0 = 0.195 - L / 2
        block("dial_marker_%d" % k, (r0 * math.cos(a), r0 * math.sin(a), 0.0545), (L, 0.004, 0.002), brass, rot=a)
    for k in range(4):
        a = math.pi / 2 * k
        bm = bmesh.new()
        p = [bm.verts.new((0.144, -0.012, 0.0)), bm.verts.new((0.17, 0.0, 0.0)), bm.verts.new((0.144, 0.012, 0.0)),
             bm.verts.new((0.144, -0.012, 0.003)), bm.verts.new((0.17, 0.0, 0.003)), bm.verts.new((0.144, 0.012, 0.003))]
        bm.faces.new((p[0], p[1], p[2]))
        bm.faces.new((p[5], p[4], p[3]))
        bm.faces.new((p[0], p[3], p[4], p[1]))
        bm.faces.new((p[1], p[4], p[5], p[2]))
        bm.faces.new((p[2], p[5], p[3], p[0]))
        complete_mesh(bm, "cardinal_pointer_%d" % k, red if k == 1 else brass, Matrix.Translation((0.0, 0.0, 0.053)) @ Matrix.Rotation(a, 4, "Z"), smooth=False)
    # pivot, jewel cap and the suspended diamond needle
    cyl("pivot_pin", (0.0, 0.0, 0.052), (0.0, 0.0, 0.0745), 0.005, steel, 12)
    nm = Matrix.Translation((0.0, 0.0, 0.070)) @ Matrix.Rotation(math.radians(74.0), 4, "Z")
    needle_half("needle_north", 0.165, red, nm)
    needle_half("needle_south", -0.165, steel, nm)
    lathe("jewel_cap", [(0.0, 0.0700), (0.011, 0.0715), (0.010, 0.0760), (0.005, 0.0790), (0.0, 0.0795)], brass, segs=20)
    # crystal
    lathe("crystal", [(0.0, 0.0805), (0.2075, 0.0805), (0.2075, 0.0835), (0.0, 0.0855)], glass, segs=48)
    # three-knuckle hinge at the back (+Y)
    hy, hz = 0.256, 0.090
    block("hinge_leaf_case", (0.0, 0.243, 0.076), (0.10, 0.026, 0.030), brass, bevel=0.003)
    for i, x0 in enumerate((-0.05, -0.016, 0.018)):
        cyl("hinge_knuckle_%d" % i, (x0, hy, hz), (x0 + 0.032, hy, hz), 0.012, brass, 20)
    cyl("hinge_pin", (-0.054, hy, hz), (0.054, hy, hz), 0.005, steel, 12)
    # lid, standing open behind the case (rotated about the hinge axis)
    pivot = Vector((0.0, hy, hz))
    open_m = Matrix.Translation(pivot) @ Matrix.Rotation(math.radians(-104.0), 4, "X") @ Matrix.Translation(-pivot)
    lathe("lid_shell", [(.22, .100), (0.232, 0.100), (0.250, 0.093), (0.252, 0.084), (0.243, 0.084),
                        (0.228, 0.092), (.22,.092),(.22,.100)], brass, segs=56, matrix=open_m)
    block("lid_hinge_leaf", (0.0, 0.244, 0.093), (0.10, 0.03, 0.012), brass, bevel=0.002).data.transform(open_m)
    # sighting slot frame and wire in the lid
    # front lug and thumb sighting loop
    block("front_lug", (0.0, -0.250, 0.038), (0.06, 0.04, 0.026), brass, bevel=0.004)
    ring("thumb_loop", (0.0, -0.300, 0.038), 0.040, 0.0085, brass, Matrix.Rotation(math.radians(12.0), 4, "X"))

    GEO.clear()
    group('Rose - baked enamel and graduation track')
    card=finish('Midnight compass rose',(.055,.084,.118),.351,coat=.142,sz=504,paint=rose)
    turn(card,(0,0,0),[(.2065,.049),(.2065,.054)],56,planar=lambda p:(p.x/.42+.5,p.y/.42+.5))
    group('Lid - engraved face around open sight aperture')
    plate=finish('Engraved sunburst',(.842,.63,.299),.341,metal=.96,sz=332,paint=engraving)
    rows=[]
    uv=[]
    # Sample both edges with an identical angle list, including all four
    # corner rays. The sight aperture is open through the lid.
    angles=[TAU*j/72 for j in range(72)]
    for x in (-.016,.016):
        for y in (-.193,.114):
            angles.append(atan2(y,x)%TAU)
    angles.sort()
    for outer,h in ((True,.092),(True,.1),(False,.1),(False,.092)):
        row=[]
        for a in angles:
            d=radial(a)
            if outer:
                r=.224
            else:
                r=min(.016/max(1e-7,abs(d.x)),(.114 if d.y>0 else .193)/max(1e-7,abs(d.y)))
            row.append(open_m@(r*d+h*Z))
        rows.append(row)
    inverse=open_m.inverted()
    loft(plate,rows,smooth=False,closed=True,planar=lambda p:((inverse@p).x/.46+.5,.5-(inverse@p).y/.46))
    for side in (-1,1):
        p=open_m@V((side*.018,-.198,.091))
        q=open_m@V((side*.018,.119,.091))
        axle(brass,p,q,.004,10)
    axle(steel,open_m@V((0,-.205,.095)),open_m@V((0,.121,.095)),.00165,9)
    for side in (-1,1):
        halo(steel,(side*.04,.256,.09),.0118,.0015,14,X,5)
    group('Dial - ruby cabochon')
    oval(red,(0,0,.079),(.0047,.0047,.002),12,5)
    assemble()
