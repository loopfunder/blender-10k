"""Deterministic Blender 5.3.0 builder for o0003: Twin-Lens Reflex Camera."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=16.0,
                  grain_amp=0.08, streak_x=1.0, streak_y=1.0,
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


def _finish_mesh(bm, name, mat, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), uv_scale=2.8, smooth=True):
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
    return _finish_mesh(bm, name, mat, loc=loc, rot=rot, smooth=smooth)


def _add_bevel_box(name, size, loc, rot=(0.0, 0.0, 0.0), bevel=0.015, segs=4, mat=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs, affect="EDGES", clamp_overlap=True)
    return _finish_mesh(bm, name, mat, loc=loc, rot=rot)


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


def tint(p,q,t):
    a = sat(t)
    return tuple(x+a*(y-x) for x,y in zip(p,q))


def mix(rgb,f):
    return tuple(x*f for x in rgb)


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


def fascia(u,v,a,b,c,n):
    x,y=2.713*(u-.5),v-.5
    col=(.094,.102,.114)
    if lettering(x,y,'6X6',.067,2) or abs(x)>1.312 or abs(y)>.439:
        col=(.925,.912,.835)
    if .811<abs(x)<1.151 and abs(y)<.026:col=(.818,.622,.32)
    return col,.26+.036*c,.036*n


def engraving(u,v,a,b,c,n):
    x,y=2*u-1,2*v-1
    r=hypot(x,y)
    ink=(.068,.066,.072)
    paint=(.941,.88,.692)
    red=(.967,.235,.064)
    col=ink
    if .67<r<.976:
        angle=atan2(x,y)
        if lettering(angle*.832,r-.814,'F 3.5    75 MM',.017,2) or lettering(atan2(x,-y)*.824,.832-r,'REFLEX   6X6',.016,2):
            col=paint
        if .793<r<.858 and abs(abs(angle)-1.571)<.037:
            col=red
        if abs(r-.714)<.009 or abs(r-.937)<.009: col=paint
    if .031<r<.65:
        theta=atan2(y,x)
        k=.5+.5*cos(10*theta-4*r)
        col=tint((.075,.133,.219),(.364,.628,.548),sat(.47+.41*k+.26*c))
        if r<.297+.009*cos(10*theta):col=(.023,.026,.031)
        if .597<r<.621: col=(.304,.051,.268)
    return mix(col,1+.065*n+.06*b),.246+.048*c,.046*c+.031*n



def build():
    leather = _pbr_textures(
        "PebbleLeather", (0.08, 0.08, 0.09), roughness=0.68, metallic=0.04,
        grain_scale=28.0, grain_amp=0.14, normal_strength=0.75, coat=0.15, coat_rough=0.28, tex_sz=128,
    )
    chrome = _pbr_textures(
        "SatinChrome", (0.82, 0.84, 0.86), roughness=0.18, metallic=0.95,
        grain_scale=18.0, grain_amp=0.05, streak_x=2.8, streak_y=0.6,
        normal_strength=0.30, coat=0.35, coat_rough=0.10, tex_sz=96,
    )
    glass = _pbr_textures(
        "CoatedLensGlass", (.053,.154,.172), roughness=.081, metallic=.449,
        grain_scale=8.0, grain_amp=0.04, normal_strength=0.15, coat=0.85, coat_rough=0.04, tex_sz=64,
    )
    brass = _pbr_textures(
        "BrassDial", (0.82, 0.65, 0.24), roughness=0.24, metallic=0.92,
        grain_scale=16.0, grain_amp=0.07, normal_strength=0.40, coat=0.30, coat_rough=0.15, tex_sz=64,
    )

    _add_bevel_box("CameraBody", (0.324, 0.392, 0.52), loc=(0.0, 0.0, 0.29), bevel=0.031, segs=5, mat=leather)
    _add_bevel_box("Base",(.339,.403,.043),(0,0,.0215),bevel=.012,segs=4,mat=chrome)
    _add_bevel_box("Top",(.339,.405,.036),(0,0,.551),bevel=.013,segs=4,mat=chrome)
    _add_bevel_box("FrontLensPlate", (.031,.314,.481), loc=(.169,0,.29), bevel=.008, segs=4, mat=chrome)

    for idx, z_pos in enumerate((0.18, 0.39)):
        _add_lathe(f"LensBarrel_{idx}", [
            (0.0, -0.02), (0.105, -0.02), (0.105, 0.04), (0.092, 0.055),
            (0.096, 0.095), (0.082, 0.115), (0.070, 0.115), (0.064, 0.08), (0.0, 0.08),
        ], 56, chrome, loc=(0.14, 0.0, z_pos), rot=(0.0, math.pi * 0.5, 0.0))
        _add_sphere(f"LensGlass_{idx}", .065, 32, 13, loc=(.224, 0., z_pos), scale=(.336,1.,1.), mat=glass)

    _add_lathe("ViewfinderHood", [
        (0.201, 0.56), (0.201, 0.62), (0.202, 0.788), (0.188, 0.788), (0.183, 0.60), (0.0, 0.60),
    ], 4, leather, rot=(0.0, 0.0, math.pi * 0.25), smooth=False)
    _add_sphere("FinderLens", 0.11, 28, 16, loc=(0.0, 0.0, 0.59), scale=(1.0, 1.0, 0.2), mat=glass)
    _add_lathe("ShutterButton", [(0.0, 0.0), (0.024, 0.0), (0.024, 0.03), (0.016, 0.038), (0.0, 0.038)], 24, brass, loc=(0.185,-.117,.093), rot=(0.0, math.pi * 0.5, 0.0))

    for side_y, z_pos, r, m in ((.202,.208,.084,chrome),(.202,.436,.048,brass),(-.202,.275,.089,chrome)):
        sign = 1.0 if side_y > 0 else -1.0
        _add_lathe(f"Dial_{z_pos:.2f}_{int(sign)}", [
            (0.0, -0.02), (r, -0.02), (r, 0.045), (r * 0.82, 0.065), (0.0, 0.065),
        ], 36, m, loc=(0.0, side_y, z_pos), rot=(-sign * math.pi * 0.5, 0.0, 0.0))


    GEO.clear()
    steel=finish('Black anodized',(.149,.145,.146),.327,.66,'turned',160)
    letter=finish('Ivory lens enamel',None,.243,.246,sz=384,coat=.225,paint=engraving)
    signal=finish('Release index',(.964,.188,.063),.313,.171,sz=96)
    glass.node_tree.nodes.get('Principled BSDF').inputs['Alpha'].default_value=.462
    glass.surface_render_method='BLENDED'
    group('Enclosure - leather doors and trim')
    box(steel,(-.164,0,.288),(.022,.342,.478),.011)
    box(leather,(-.173,0,.288),(.014,.326,.462),.006)
    box(steel,(.185,0,.29),(.008,.294,.461),.003)
    for side in (-1,1):
        box(steel,(0,.196*side,.29),(.271,.012,.451),.006)
        box(leather,(0,.202*side,.29),(.261,.009,.443),.004)
        for z in (.095,.495):
            for x in (-.104,.105):
                drum(chrome,(x,.206*side,z),.008,.01,12,Y)
                box(steel,(x,.212*side,z),(.011,.003,.003))
        for z in (.076,.504):
            drum(chrome,(.189,.135*side,z),.008,.011,14,X)
            box(steel,(.196,.135*side,z),(.003,.011,.003))
        # Leather strap eye and bracket.
        box(chrome,(-.121,.209*side,.423),(.041,.019,.089),.005)
        halo(chrome,(-.134,.223*side,.429),.039,.006,22,Y)
        drum(steel,(-.114,.22*side,.423),.012,.012,12,Y)
        for z in (.185,.417):
            drum(chrome,(-.169,.171*side,z),.009,.148,12,Z)
        for dx in (-.122,.122):
            box(steel,(dx,.168*side,.021),(.043,.038,.032),.004)
    group('Film - latch and card bracket')
    for y in (-.097,.097):
        box(chrome,(-.184,y,.312),(.013,.018,.149),.005)
    box(chrome,(-.184,0,.237),(.013,.211,.019),.004)
    box(steel,(-.182,0,.31),(.009,.173,.128),.004)
    box(brass,(-.182,0,.06),(.019,.079,.068),.008)
    drum(steel,(-.194,0,.057),.018,.011,16,X)
    drum(chrome,(-.198,0,.057),.011,.008,12,X)
    group('Finder - folding panels and magnifier')
    for side in (-1,1):
        box(steel,(side*.142,0,.697),(.014,.293,.195),.005)
        box(steel,(0,side*.142,.696),(.276,.014,.196),.005)
        for j in (-1,1):
            drum(chrome,(j*.145,side*.145,.699),.006,.185,12,Z)
        drum(chrome,(0,side*.141,.573),.01,.239,14,X)
        box(leather,(0,.151*side,.696),(.254,.013,.165),.005)
        box(leather,(side*.151,0,.696),(.013,.272,.165),.005)
        for k in (-1,1):
            beam(steel,(-.126,side*.157,.698),(.126,side*.157,.698+k*.068),.006,.006)
    box(chrome,(.16,0,.701),(.014,.234,.113),.005)
    box(steel,(.168,0,.701),(.007,.217,.098),.003)
    badge=finish('Six by six',None,.331,.181,sz=160,paint=fascia)
    pts=[V((.174,y,z)) for y,z in ((-.106,.662),(.106,.662),(.106,.74),(-.106,.74))]
    loft(steel,[[p-.005*X for p in pts],pts],end=False,smooth=False)
    emit(badge,pts,[(0,1,2,3)],[[(0,0),(1,0),(1,1),(0,1)]])
    halo(chrome,(0,0,.603),.109,.009,28)
    group('Optics - indexed twin barrels')
    for i,z in enumerate((.18,.39)):
        axis=V((0,0,z))
        turn(steel,axis,[(.093,.183),(.103,.187),(.103,.207),(.093,.212)],40,X)
        for k in range(32):
            a=TAU*k/32
            n=Y*cos(a)+Z*sin(a)
            box(chrome,axis+X*.198+n*.103,(.016,.004,.005),rot=Matrix.Rotation(a,3,'X'))
        chart=lambda p:(.5+p.y/.187,.5+(p.z-z)/.187)
        turn(letter,axis,[(.064,.237),(.062,.241),(.062,.226)],48,X,planar=chart)
        turn(letter,axis,[(.088,.244),(.088,.26),(.061,.26),(.061,.241)],52,X,True,False,chart)
        halo(chrome,axis+.26*X,.088,.003,48,X)
        halo(steel,axis+.259*X,.062,.003,42,X)
        drum(signal,(.197,-.119,z),.007,.019,14,X)
        for y in (-.119,.119):
            drum(chrome,(.197,y,z+.051),.011,.02,14,X)
            box(steel,(.208,y,z+.051),(.003,.015,.003))
    group('Control - advance wheel and focus scales')
    for side,z,r in ((1,.208,.084),(1,.436,.048),(-1,.275,.089)):
        drum(steel,(0,side*.257,z),.81*r,.029,28,Y,.004)
        drum(chrome,(0,side*.272,z),.601*r,.009,24,Y,.003)
        drum(steel,(0,side*.28,z),.48*r,.012,24,Y,.003)
        drum(brass,(0,side*.286,z),.17*r,.012,18,Y,.002)
        for i in range(30):
            a=TAU*i/30
            q=X*cos(a)+Z*sin(a)
            box(steel,q*r+V((0,side*.228,z)),(.006,.034,.005),rot=Matrix.Rotation(-a,3,'Y'))
            box(chrome,q*(.683*r)+V((0,side*.272,z)),(.008,.004,.0035),rot=Matrix.Rotation(-a,3,'Y'))
    beam(chrome,(0,-.291,.275),(-.058,-.291,.143),.023,.018,.004)
    drum(steel,(-.058,-.308,.143),.018,.054,16,Y,.004)
    drum(chrome,(-.058,-.337,.143),.013,.012,16,Y)
    assemble()
    _ground_scene()
