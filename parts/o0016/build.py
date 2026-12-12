"""Deterministic Blender 5.3.0 builder for o0016: Glass Honey Dipper Jar."""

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


def _add_sphere(name, r, segs, rings_n, loc, mat=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings_n, radius=r)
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


def hive_label(u,v,a,b,c,n):
    x,y=u-.5,v-.5
    ink=(.228,.135,.06)
    honey=(.848,.482,.071)
    cream=(.971,.862,.613)
    shade=1+.057*a+.048*b+.033*n
    d=max(abs(x),abs(.5*x+.86603*y),abs(-.5*x+.86603*y))
    col=ink if .342<d<.354 else honey if .319<d<.329 else cream
    if lettering(x,y+.091,'HONEY',.0184) or lettering(x,y+.232,'CLOVER',.0091):
        col=ink
    if abs(abs(x)-.204)<.059 and abs(y-.084)<.004:
        col=honey
    z=y-.146
    if abs(x)<.239 and abs(z)<.174:
        for side in (-1,1):
            dx=x*side
            wing=((dx-.128)*.93-(z-.039)*.38)**2/.067**2+((dx-.128)*.38+(z-.039)*.93)**2/.103**2
            if .74<wing<1:col=ink
            if (dx-.004)**2+(z-.106)**2<.045**2:col=ink
            if .125<z<.174 and abs((z-.113)-dx)<.006:col=ink
        abdomen=hypot(x/.067,(z+.032)/.107)
        if abdomen<1:
            col=ink if abdomen>.784 or cos((z+.024)*129)>.023 else honey
    return mix(col,shade),.694+.099*n,.11*c+.127*n



def build():
    glass = _pbr_textures(
        "ClearJarGlass", (.47,.497,.448), roughness=0.06, metallic=0.05,
        grain_scale=10.0, grain_amp=0.03, normal_strength=0.12, coat=0.90, coat_rough=0.04, tex_sz=64,
    )
    honey = _pbr_textures(
        "GoldenAmberHoney", (.884,.468,.016), roughness=0.08, metallic=0.0,
        grain_scale=9.0, grain_amp=0.08, normal_strength=0.18, coat=0.88, coat_rough=0.05, tex_sz=64,
    )
    cork = _pbr_textures(
        "NaturalCork", (0.64, 0.48, 0.30), roughness=0.86, metallic=0.0,
        grain_scale=30.0, grain_amp=0.18, normal_strength=0.62, tex_sz=64,
    )
    beech = _pbr_textures(
        "TurnedBeechwood", (0.76, 0.58, 0.36), roughness=0.40, metallic=0.0,
        grain_scale=12.0, grain_amp=0.14, streak_x=4.0, streak_y=0.7, normal_strength=0.38, coat=0.22, coat_rough=0.18, tex_sz=64,
    )

    jx, jy = -0.05, 0.0
    _add_lathe("HexGlassBody", [
        (0.0, 0.0), (0.215, 0.0), (0.232, 0.025), (0.232, 0.380),
        (0.185, 0.440), (0.145, 0.460), (0.130, 0.460), (0.168, 0.420),
        (0.212, 0.365), (0.212, 0.032), (0.0, 0.032),
    ], 6, glass, loc=(jx, jy, 0.0), smooth=False)

    _add_lathe("GlassThreadedNeck", [
        (0.128, 0.455), (0.142, 0.455), (0.146, 0.485), (0.160, 0.505),
        (0.158, 0.530), (0.132, 0.534), (0.128, 0.455),
    ], 44, glass, loc=(jx, jy, 0.0))

    _add_lathe("AmberHoneyFill", [
        (0.0, 0.030), (0.211, 0.030), (.212, .350), (0.194, 0.385), (0.0, 0.388),
    ], 6, honey, loc=(jx, jy, 0.0), smooth=False)

    _add_lathe("NeckTwineWrap", [
        (0.142, 0.442), (0.156, 0.446), (0.156, 0.478), (0.142, 0.482), (0.142, 0.442),
    ], 42, cork, loc=(jx, jy, 0.0))

    _add_lathe("CorkStopper", [
        (0.0, 0.0), (0.112, 0.0), (0.126, 0.065), (0.132, 0.125),
        (0.122, 0.142), (0.0, 0.142),
    ], 42, cork, loc=(.259, -.145, 0.))

    tilt = 1.706
    dipper_base = (jx+.126,0,.588)
    dipper_profile = [
        (0.0, -0.055), (0.038, -0.045), (0.054, -0.032), (0.032, -0.020),
        (0.056, -0.006), (0.032, 0.008), (0.056, 0.022), (0.032, 0.036),
        (0.052, 0.050), (0.024, 0.064), (0.0, 0.064),
    ]
    _add_lathe("HoneyDipperGroovedHead", dipper_profile, 36, beech, loc=dipper_base, rot=(0.0, -tilt, 0.0))

    dx, dz = math.sin(-tilt), math.cos(-tilt)
    shaft_pts = [
        (dipper_base[0] + dx * 0.05, 0.0, dipper_base[2] + dz * 0.05),
        (dipper_base[0] + dx * 0.34, 0.0, dipper_base[2] + dz * 0.34),
        (dipper_base[0] + dx * .433, 0.0, dipper_base[2] + dz * .433),
    ]
    _add_tube("HoneyDipperShaft", shaft_pts, [0.018, 0.020, 0.022], 32, beech)
    _add_sphere("HoneyDipperFinial", 0.034, 19, 10, loc=shaft_pts[-1], mat=beech)


    GEO.clear()
    glass.node_tree.nodes.get('Principled BSDF').inputs['Alpha'].default_value=.153
    glass.surface_render_method='BLENDED'
    group('Pressed paper label - clover bee')
    paper=finish('Honey label',(.97,.862,.613),.69,sz=270,paint=hive_label)
    # The die-cut paper is fitted into the front flat of the six-sided jar.
    rows=[]
    for y in (-.198,-.205):
        rows.append([V((jx+.117*cos(TAU*(i+.5)/6),y,.213+.117*sin(TAU*(i+.5)/6))) for i in range(6)])
    loft(paper,rows,planar=lambda p:((p.x-jx)/.264+.5,(p.z-.213)/.264+.5))
    group('Tie - beeswaxed hemp and double bow')
    twine=finish('Waxed linen',(.872,.704,.425),.693,kind='ore')
    thread=[]
    for j in range(132):
        thread.append(V((jx,jy,.452+j*.00017))+.155*radial(TAU*j/44))
    cable(twine,thread,.005,6)
    knot=V((jx,-.161,.465))
    oval(twine,knot,(.018,.021,.017))
    for side in (-1,1):
        line=[]
        for j in range(22):
            a=TAU*j/21
            line.append(knot+V((side*.079*(1-cos(a)),.021*cos(a)-.004,.033*sin(a)+.011*(1-cos(a)))))
        cable(twine,line,.0067,7)
        cable(twine,[knot,knot+V((.019*side,-.03,-.023)),knot+V((.042*side,-.05,-.051)),knot+V((.072*side,-.064,-.09-.021*side))],.0067,7)
    group('Dipper - suspended thread of wildflower honey')
    p=V((jx+.105,0,0))
    turn(honey,p,[(.048,.382),(.03,.39),(.018,.397),(.01,.411),(.007,.438),(.006,.494),(.012,.527),(.022,.541),(.024,.557)],16)
    for i in range(6):
        x=jx+.081+i*.015
        oval(honey,(x,-.015,.544),(.018,.025,.014),11,6)
    group('Dipper - honey rim and incised marks')
    for d in (.345,.36,.375):
        halo(cork,V(dipper_base)+d*V((dx,0,dz)),.021,.0026,19,(dx,0,dz),5)
    for z,r in ((.022,.054),(-.006,.054),(-.032,.052)):
        halo(honey,V(dipper_base)+z*V((dx,0,dz)),r,.004,24,(dx,0,dz),6)
    assemble()
    _ground_scene()
