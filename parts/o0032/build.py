"""Deterministic Blender 5.3.0 builder for o0032: Brass Refracting Telescope on Tripod."""

import math
import bmesh
import bpy
from mathutils import Euler, Matrix, Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=12.0,
                  grain_amp=0.06, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.45, coat=0.0, coat_rough=0.14, tex_sz=96):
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
                 uv_scale=2.5, smooth=True):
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
    segs = max(segs, int(round(segs * 1.5)))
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


def _add_bevel_box(name, size, loc, rot=(0.0, 0.0, 0.0), bevel=0.004, segs=2, mat=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs, affect="EDGES", clamp_overlap=True)
    return _finish_mesh(bm, name, mat, loc=loc, rot=rot)


def _add_strut(name, p0, p1, w, d, mat, bevel=0.004):
    v0 = Vector(p0)
    v1 = Vector(p1)
    mid = (v0 + v1) * 0.5
    vec = v1 - v0
    length = vec.length
    quat = vec.normalized().to_track_quat("Z", "Y")
    return _add_bevel_box(name, (w, d, length), loc=mid, rot=quat.to_euler(), bevel=bevel, segs=2, mat=mat)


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


def coating(u,v,a,b,c,n):
    r=2*hypot(u-.5,v-.5)
    ring=sin(26*r+.13*b)
    f=1-.737*sat((r-.747)*4.1)
    return (.066+.047*r,(.259+.242*v+.029*ring)*f,(.311+.213*u)*f),.112+.02*a,.001*n


def engraved_circle(u,v,a,b,c,n):
    x=u*24+.5
    i=floor(x)
    dash=(x%1)*6
    t=round(dash)
    number=str(15*((-i)%24))
    cut=lettering(x%1-.5,(v-.425)*.823,number,.046)
    if abs(dash-t)<.065 and .72<v<.888:cut=True
    if abs(v-.113)<.024 or abs(v-.918)<.024:cut=True
    if cut:return (.074,.047,.023),.412,-.137
    return (.846+.054*a,.615+.047*b,.321+.038*n),.274+.023*a,.014*n



def build():
    brass = _pbr_textures(
        "PolishedBrass", (0.86, 0.68, 0.24), roughness=0.18, metallic=0.94,
        grain_scale=16.0, grain_amp=0.06, streak_x=2.8, streak_y=0.6,
        normal_strength=0.38, coat=0.40, coat_rough=0.10, tex_sz=96,
    )
    aged_brass = _pbr_textures(
        "AgedBrassTrim", (.586,.39,.18), roughness=0.28, metallic=0.88,
        grain_scale=18.0, grain_amp=0.08, normal_strength=0.48, coat=0.25, coat_rough=0.18, tex_sz=96,
    )
    mahogany = _pbr_textures(
        "OiledMahogany", (.381,.146,.063), roughness=0.30, metallic=0.0,
        grain_scale=9.0, grain_amp=0.18, streak_x=5.0, streak_y=0.8,
        normal_strength=0.52, coat=0.45, coat_rough=0.14, tex_sz=128,
    )
    chrome = _pbr_textures(
        "DrawtubeChrome", (0.86, 0.88, 0.90), roughness=0.10, metallic=0.97,
        grain_scale=20.0, grain_amp=0.04, normal_strength=0.25, coat=0.40, coat_rough=0.08, tex_sz=64,
    )
    gunmetal = _pbr_textures(
        "BluedGunmetal", (0.12, 0.15, 0.19), roughness=0.32, metallic=0.85,
        grain_scale=18.0, grain_amp=0.08, normal_strength=0.45, coat=0.25, coat_rough=0.16, tex_sz=96,
    )
    baffle = _pbr_textures(
        "OpticalBaffleBlack", (0.03, 0.032, 0.036), roughness=0.84, metallic=0.0,
        grain_scale=24.0, grain_amp=0.08, normal_strength=0.45, tex_sz=64,
    )
    glass=finish('Coated achromat',(.089,.266,.33),.07,metal=.25,coat=.794,sz=224,paint=coating)

    # 1. Splayed 3-leg mahogany tripod with upper twin rails, lower leg, clamps, spreaders, accessory tray & rubber feet
    crown_z = 0.945
    foot_r = 0.430
    spread_z = 0.440
    spread_r = 0.195

    _add_lathe("TripodCrownHead", [
        (0.0, 0.895), (0.125, 0.895), (0.132, 0.945), (0.118, 0.995), (0.085, 1.012), (0.0, 1.012),
    ], 48, aged_brass)

    for k in range(3):
        ang = k * (2.0 * math.pi / 3.0) + math.radians(20.0)
        ca, sa = math.cos(ang), math.sin(ang)
        tx, ty = -sa, ca  # tangent vector

        # Hinge clevis ears & bolt
        for side, sgn in (("L", -1.0), ("R", 1.0)):
            _add_bevel_box(
                f"CrownClevisEar_{k}_{side}", (0.036, 0.016, 0.054),
                loc=(0.118 * ca + sgn * 0.030 * tx, 0.118 * sa + sgn * 0.030 * ty, 0.938),
                rot=(0.0, 0.0, ang), bevel=0.003, segs=2, mat=gunmetal,
            )
        _add_lathe(f"CrownHingeBolt_{k}", [
            (0.0, -0.064), (0.010, -0.064), (0.010, 0.064), (0.0, 0.064),
        ], 14, aged_brass, loc=(0.118 * ca, 0.118 * sa, 0.938), rot=(math.pi * 0.5, 0.0, ang))

        top_pt = Vector((0.118 * ca, 0.118 * sa, 0.938))
        foot_pt = Vector((foot_r * ca, foot_r * sa, 0.015))
        mid_pt = top_pt.lerp(foot_pt, 0.48)
        ferr_pt = top_pt.lerp(foot_pt, 0.95)

        # Twin upper rails
        for side, sgn in (("L", -1.0), ("R", 1.0)):
            off = Vector((sgn * 0.024 * tx, sgn * 0.024 * ty, 0.0))
            _add_strut(f"TripodUpperRail_{k}_{side}", top_pt + off, mid_pt + off, 0.024, 0.026, mahogany, bevel=0.003)

        # Lower leg + clamp collar + stem + thumbwheel + brass ferrule + rubber foot
        _add_strut(f"TripodLowerLeg_{k}", top_pt.lerp(foot_pt, 0.36), ferr_pt, 0.030, 0.030, mahogany, bevel=0.004)
        _add_bevel_box(
            f"LegClampCollar_{k}", (0.044, 0.078, 0.056),
            loc=mid_pt, rot=(0.0, 0.0, ang), bevel=0.004, segs=2, mat=aged_brass,
        )
        _add_lathe(f"LegClampStem_{k}", [
            (0.0, -0.021), (0.008, -0.021), (0.008, 0.021), (0.0, 0.021),
        ], 12, gunmetal, loc=mid_pt + Vector((0.028 * ca, 0.028 * sa, 0.0)), rot=(0.0, math.pi * 0.5, ang))
        _add_lathe(f"LegClampThumbwheel_{k}", [
            (0.0, -0.008), (0.022, -0.008), (0.022, 0.008), (0.0, 0.008),
        ], 20, brass, loc=mid_pt + Vector((0.045 * ca, 0.045 * sa, 0.0)), rot=(0.0, math.pi * 0.5, ang))

        _add_strut(f"BrassFootFerrule_{k}", ferr_pt + Vector((0.0, 0.0, 0.04)), foot_pt, 0.042, 0.042, aged_brass, bevel=0.008)
        _add_lathe(f"TripodRubberFoot_{k}", [
            (0.0, 0.0), (0.024, 0.0), (0.026, 0.015), (0.020, 0.030), (0.0, 0.030),
        ], 18, baffle, loc=(foot_r * ca, foot_r * sa, 0.0))

        # Spreader arm connecting leg to central accessory tray
        leg_sp = top_pt.lerp(foot_pt, 0.54)
        _add_strut(f"SpreaderArm_{k}", (0.125 * ca, 0.125 * sa, spread_z), leg_sp, 0.014, 0.020, gunmetal, bevel=0.002)
        _add_lathe(f"SpreaderPin_{k}", [
            (0.0, -0.013), (0.008, -0.013), (0.008, 0.013), (0.0, 0.013),
        ], 14, brass, loc=(leg_sp.x, leg_sp.y, leg_sp.z))

    # Central accessory tray + brass rim + finial + 2 spare eyepieces
    _add_lathe("AccessoryTrayMahogany", [
        (0.0, 0.422), (0.145, 0.422), (0.152, 0.438), (0.148, 0.454), (0.0, 0.450),
    ], 36, mahogany)
    _add_lathe("AccessoryTrayBrassRim", [
        (0.145, 0.426), (0.158, 0.426), (0.160, 0.444), (0.152, 0.456), (0.142, 0.454), (0.145, 0.426),
    ], 48, aged_brass)
    _add_lathe("AccessoryTrayCenterFinial", [
        (0.0, 0.385), (0.026, 0.385), (0.024, 0.445), (0.018, 0.460), (0.0, 0.464),
    ], 24, brass)
    for ep_x, h_top in ((-0.070, 0.492), (0.070, 0.508)):
        _add_lathe(f"SpareEyepiece_{ep_x:+.2f}", [
            (0.0, 0.442), (0.022, 0.442), (0.022, h_top - 0.012), (0.016, h_top), (0.0, h_top),
        ], 20, brass, loc=(ep_x, 0.0, 0.0))
        _add_lathe(f"SpareEyepieceGlass_{ep_x:+.2f}", [
            (0.0, -0.003), (0.012, -0.003), (0.012, 0.003), (0.0, 0.003),
        ], 14, glass, loc=(ep_x, 0.0, h_top))

    # 2. Azimuth collar, setting circle, lock wheel & alt-azimuth yoke fork
    _add_lathe("AzimuthSettingCircle", [
        (0.0, 1.006), (0.086, 1.006), (0.086, 1.062), (0.076, 1.126), (0.0, 1.126),
    ], 36, gunmetal)
    _add_lathe("AzimuthBrassCollar", [
        (0.0, 1.055), (0.092, 1.055), (0.092, 1.088), (0.0, 1.088),
    ], 32, brass)
    _add_lathe("AzimuthLockStem", [(0.0, -0.030), (0.008, -0.030), (0.008, 0.030), (0.0, 0.030)], 14, aged_brass, loc=(0.085, 0.0, 1.045), rot=(0.0, math.pi * 0.5, 0.0))
    _add_lathe("AzimuthLockWheel", [(0.0, -0.008), (0.026, -0.008), (0.026, 0.008), (0.0, 0.008)], 24, brass, loc=(0.112, 0.0, 1.045), rot=(0.0, math.pi * 0.5, 0.0))

    _add_bevel_box("YokeBaseBridge", (0.072, 0.252, 0.042), loc=(0.0, 0.0, 1.132), bevel=0.005, segs=2, mat=gunmetal)
    pivot_z = 1.240
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        _add_bevel_box(f"YokeForkArm_{side}", (0.052, 0.026, 0.144), loc=(0.0, sgn * 0.114, 1.195), bevel=0.004, segs=2, mat=gunmetal)
        _add_lathe(f"TrunnionBearing_{side}", [(0.0, -0.019), (0.032, -0.019), (0.032, 0.019), (0.0, 0.019)], 24, aged_brass, loc=(0.0, sgn * 0.114, pivot_z), rot=(math.pi * 0.5, 0.0, 0.0))
        _add_lathe(f"TrunnionAxle_{side}", [(0.0, -0.040), (0.012, -0.040), (0.012, 0.040), (0.0, 0.040)], 16, gunmetal, loc=(0.0, sgn * 0.105, pivot_z), rot=(math.pi * 0.5, 0.0, 0.0))
        _add_lathe(f"AltitudeTensionWheel_{side}", [(0.0, -0.010), (0.036, -0.010), (0.036, 0.010), (0.0, 0.010)], 28, brass, loc=(0.0, sgn * 0.145, pivot_z), rot=(math.pi * 0.5, 0.0, 0.0))

    # Altitude slow-motion rod + turnbuckle connecting yoke bridge to OTA
    _add_bevel_box("AltBraceBotLug", (0.026, 0.026, 0.026), loc=(-0.055, 0.0, 1.148), bevel=0.003, segs=2, mat=aged_brass)
    _add_bevel_box("AltBraceTopLug", (0.026, 0.026, 0.028), loc=(-0.145, 0.0, 1.255), bevel=0.003, segs=2, mat=aged_brass)
    _add_strut("AltSlowMotionRod", (-0.055, 0.0, 1.148), (-0.145, 0.0, 1.255), 0.014, 0.014, chrome, bevel=0.002)
    _add_lathe("AltTurnbuckleSleeve", [(0.0, -0.034), (0.016, -0.034), (0.016, 0.034), (0.0, 0.034)], 20, brass, loc=(-0.100, 0.0, 1.201), rot=(0.0, -0.68, 0.0))

    # 3. Optical Tube Assembly (tilted 24 deg upward along +X)
    tilt = Euler((0.0, math.radians(66.0), 0.0), "XYZ").to_matrix()
    ota_origin = Vector((0.0, 0.0, pivot_z))

    def ota_xform(local_pt, extra_rot=(0.0, 0.0, 0.0)):
        w_loc = ota_origin + (tilt @ Vector(local_pt))
        m_rot = tilt @ Euler(extra_rot, "XYZ").to_matrix()
        return w_loc, m_rot.to_euler()

    # Cradle collar
    l_c, r_c = ota_xform((0.0, 0.0, 0.0))
    _add_lathe("OTACradleCollar", [(0.0, -0.065), (0.092, -0.065), (0.092, 0.065), (0.0, 0.065)], 36, aged_brass, loc=l_c, rot=r_c)

    # Main brass optical tube
    _add_lathe("MainBrassOpticalTube", [
        (0.0, -0.340), (0.072, -0.340), (0.088, -0.100), (0.096, 0.250), (0.096, 0.525), (0.0, 0.525),
    ], 64, brass, loc=l_c, rot=r_c)

    # Dew shield + interior baffle + objective glass
    _add_lathe("BrassDewShield", [
        (0.0, 0.505), (.104,.505),(.111,.53),(.111,.754),(.113,.76),(.109,.766),(.098,.766),(.096,.763), (0.095, 0.535), (0.0, 0.535),
    ], 64, brass, loc=l_c, rot=r_c)
    _add_lathe("DewShieldInteriorBaffle", [
        (0.0, 0.538), (0.095, 0.538), (0.096, 0.745), (0.088, 0.745), (0.085, 0.550), (0.0, 0.550),
    ], 56, baffle, loc=l_c, rot=r_c)
    # Focuser tailpiece, drawtube, rack & pinion + dual handwheels
    _add_lathe("FocuserTailpiece", [
        (0.0, -0.490), (0.036, -0.490), (0.056, -0.420), (0.064, -0.328), (0.0, -0.328),
    ], 32, aged_brass, loc=l_c, rot=r_c)
    _add_lathe("FocuserDrawtube", [
        (0.0, -0.600), (0.031, -0.600), (0.031, -0.480), (0.0, -0.480),
    ], 28, chrome, loc=l_c, rot=r_c)

    l_rp, r_rp = ota_xform((0.0, 0.0, -0.455))
    _add_bevel_box("RackPinionHousing", (0.036, 0.068, 0.062), loc=l_rp, rot=r_rp, bevel=0.004, segs=2, mat=gunmetal)
    _add_bevel_box("FocuserRackBar", (0.012, 0.014, 0.140), loc=ota_xform((-0.030, 0.0, -0.520))[0], rot=r_rp, bevel=0.002, segs=1, mat=aged_brass)
    l_ps, r_ps = ota_xform((0.0, 0.0, -0.455), extra_rot=(math.pi * 0.5, 0.0, 0.0))
    _add_lathe("FocuserPinionShaft", [(0.0, -0.092), (0.008, -0.092), (0.008, 0.092), (0.0, 0.092)], 16, chrome, loc=l_ps, rot=r_ps)
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        l_hw, r_hw = ota_xform((0.0, sgn * 0.088, -0.455), extra_rot=(math.pi * 0.5, 0.0, 0.0))
        _add_lathe(f"FocuserHandwheel_{side}", [(0.0, -0.009), (0.040, -0.009), (0.040, 0.009), (0.0, 0.009)], 28, brass, loc=l_hw, rot=r_hw)

    # Star diagonal & eyepiece
    l_sd, r_sd = ota_xform((0.0, 0.0, -0.615))
    _add_bevel_box("StarDiagonalBody", (0.068, 0.056, 0.068), loc=l_sd, rot=r_sd, bevel=0.006, segs=2, mat=gunmetal)
    _add_bevel_box("StarDiagonalBackPlate", (0.014, 0.048, 0.056), loc=ota_xform((0.0, 0.0, -0.648))[0], rot=r_sd, bevel=0.003, segs=1, mat=aged_brass)
    l_ep, r_ep = ota_xform((-0.025, 0.0, -0.615), extra_rot=(0.0, -math.pi * 0.5, 0.0))
    _add_lathe("EyepieceBrassBarrel", [(0.0, -0.020), (0.029, -0.020), (0.029, 0.116), (0.0, 0.116)], 28, brass, loc=l_ep, rot=r_ep)
    _add_lathe("EyepieceRubberCup", [(0.0, 0.110), (0.026, 0.110), (0.031, 0.142), (0.020, 0.142), (0.0, 0.125)], 24, baffle, loc=l_ep, rot=r_ep)
    _add_lathe("EyepieceOcularLens", [(0.0, -0.003), (0.016, -0.003), (0.016, 0.003), (0.0, 0.003)], 16, glass, loc=ota_xform((-0.142, 0.0, -0.615))[0], rot=r_ep)

    # 4. Collimated finder scope mounted above OTA (-X in local OTA frame = upward)
    f_x = -0.142
    for f_idx, fz in enumerate((-0.12, 0.10)):
        _add_bevel_box(f"FinderFoot_{f_idx}", (0.028, 0.034, 0.032), loc=ota_xform((-0.095, 0.0, fz))[0], rot=r_c, bevel=0.003, segs=1, mat=aged_brass)
        _add_bevel_box(f"FinderStanchion_{f_idx}", (0.042, 0.018, 0.016), loc=ota_xform((-0.118, 0.0, fz))[0], rot=r_c, bevel=0.002, segs=1, mat=gunmetal)
        _add_lathe(f"FinderRing_{f_idx}", [(0.026, -0.014), (0.038, -0.014), (0.038, 0.014), (0.026, 0.014), (0.026, -0.014)], 24, aged_brass, loc=ota_xform((f_x, 0.0, fz))[0], rot=r_c)
        for ang_deg in (30, 150, 270):
            ra = math.radians(ang_deg)
            lx = f_x + 0.038 * math.cos(ra)
            ly = 0.038 * math.sin(ra)
            l_sc, r_sc = ota_xform((lx, ly, fz), extra_rot=(0.0, math.pi * 0.5, ra))
            _add_lathe(f"FinderCollimScrew_{f_idx}_{ang_deg}", [(0.0, -0.011), (0.005, -0.011), (0.005, 0.011), (0.0, 0.011)], 10, brass, loc=l_sc, rot=r_sc)

    l_ft, r_ft = ota_xform((f_x, 0.0, 0.0))
    _add_lathe("FinderScopeTube", [
        (0.0, -0.340), (0.022, -0.340), (0.020, -0.220), (0.026, -0.180),
        (0.028, 0.140), (0.033, 0.252), (0.0, 0.252),
    ], 28, brass, loc=l_ft, rot=r_ft)
    _add_lathe("FinderObjectiveGlass", [(0.0, -0.004), (0.026, -0.004), (0.026, 0.004), (0.0, 0.004)], 18, glass, loc=ota_xform((f_x, 0.0, 0.252))[0], rot=r_c)


    GEO.clear()
    def station(z,x=0,y=0):
        return ota_origin+tilt@V((x,y,z))
    axis=tilt@Z
    group('Optics - coated doublet and retaining cell')
    turn(glass,ota_origin,[(.048,.656),(.091,.676),(.088,.703),(.077,.712),(.047,.716),(.014,.719)],52,axis,planar=lambda p:(.5+(p-ota_origin).dot(tilt@X)/.18,.5+(p-ota_origin).y/.18))
    halo(gunmetal,station(.711),.084,.0047,44,axis,5)
    group('Optics - spun shoulders and shadow lines')
    for i,(z,r,t) in enumerate(((.748,.112,.003),(.725,.111,.003),(.547,.111,.004),(.504,.101,.004),(.487,.096,.006),(.073,.092,.005),(-.066,.09,.005),(-.334,.073,.005),(-.418,.057,.004),(-.488,.038,.004),(-.586,.031,.003))):
        halo((gunmetal,aged_brass,brass)[i%3],station(z),r,t,42,axis,5)
    group('Finder - collars, eye cup and dew shade')
    for z,r in ((-.326,.022),(-.256,.021),(.191,.03),(.238,.033)):
        halo(gunmetal,station(z,f_x),r,.0032,22,axis,5)
    turn(baffle,station(-.332,f_x),[(.014,-.028),(.024,-.028),(.026,-.024),(.021,.012),(.012,.012)],22,axis,closed=True)
    drum(glass,station(-.344,f_x),.013,.012,18,axis)
    group('Focus - rack, graduated drawtube and knurled wheels')
    for j in range(15):
        z=-.583+j*.006
        box(chrome,station(z,-.036),(.005,.014,.0032),0,tilt)
    for j in range(19):
        z=-.582+j*.0048
        box(gunmetal,station(z,0,-.031),(.021 if j%5==0 else .011,.0022,.0018),0,tilt)
    for sign in (-1,1):
        for wheel,r in ((station(-.455,0,sign*.088),.04),(V((0,sign*.145,pivot_z)),.036)):
            drum(gunmetal,wheel,.77*r,.024,24,Y,.003)
            drum(brass,wheel,.45*r,.028,18,Y,.002)
            drum(chrome,wheel,r*.267,.035,6,Y)
            for j in range(16):
                a=j*TAU/16
                q=wheel+r*(X*sin(a)+Z*cos(a))
                box(aged_brass,q,(.005,.017,.0048),0,Matrix.Rotation(a,3,'Y'))
    group('Mount - engraved azimuth circle')
    scale=finish('Incised azimuth scale',(.837,.602,.242),.328,metal=.889,kind='turned',sz=592,paint=engraved_circle)
    loft(scale,[[.093*radial(j*TAU/72+pi*.5)+Z*h for j in range(72)] for h in (1.057,1.086)],repeats=1,vscale=1/.029)
    for h in (1.054,1.089):
        halo(brass,(0,0,h),.091,.0045,48,Z,5)
    box(gunmetal,(0,-.086,1.102),(.012,.018,.034),.002)
    box(chrome,(0,-.095,1.1),(.003,.003,.021))
    group('Mount - clamp shoes and hinge caps')
    for i in range(3):
        a=i*TAU/3+math.radians(20)
        w=radial(a)
        t=Z.cross(w)
        top=w*.118+.938*Z
        foot=w*foot_r+.015*Z
        mid=top.lerp(foot,.48)
        for sign in (-1,1):
            drum(brass,top+t*sign*.061,.017,.013,12,t,.003)
            drum(gunmetal,top+t*sign*.068,.009,.01,6,t)
            drum(gunmetal,mid+t*sign*.039,.011,.009,8,t)
        drum(gunmetal,mid+.053*w,.014,.007,14,w)
        for j in range(10):
            b=j*TAU/10
            box(aged_brass,mid+.045*w+.022*(t*cos(b)+Z*sin(b)),(.012,.005,.0038),0,Matrix.Rotation(a,3,'Z')@Matrix.Rotation(b,3,'X'))
    group('Tray - spare ocular caps')
    for x,h in ((-.07,.492),(.07,.508)):
        halo(baffle,(x,0,h),.017,.0035,18,Z,5)
        halo(gunmetal,(x,0,h-.019),.022,.003,18,Z,5)
    assemble()
    _ground_scene()
