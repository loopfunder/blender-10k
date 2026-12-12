"""Deterministic Blender 5.3.0 builder for o0009: Ceramic Teapot with Bamboo Handle."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=12.0,
                  grain_amp=0.08, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.6, coat=0.0, coat_rough=0.14, tex_sz=128, speckle=0.0):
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
            n2 = noise.noise(p * 3.1)
            val = 0.65 * n1 + 0.35 * n2
            sp_dark = 1.0
            if speckle > 0.0:
                sp = noise.noise(Vector((u * 42.0 + seed_off, v * 42.0, seed_off)))
                if sp > 0.56:
                    sp_dark = 1.0 - speckle
            h_grid[y][x] = val
            idx = (y * tex_sz + x) * 4
            shade = (1.0 + val * grain_amp * 2.0) * sp_dark
            alb_px[idx] = max(0.0, min(1.0, base_rgb[0] * shade))
            alb_px[idx + 1] = max(0.0, min(1.0, base_rgb[1] * shade))
            alb_px[idx + 2] = max(0.0, min(1.0, base_rgb[2] * shade))
            alb_px[idx + 3] = 1.0

            r_val = max(0.04, min(0.98, roughness + val * 0.09))
            orm_px[idx] = 1.0
            orm_px[idx + 1] = r_val
            orm_px[idx + 2] = metallic
            orm_px[idx + 3] = 1.0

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
                 uv_scale=2.2, smooth=True):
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


def _add_tube(name, points, radii, segs, mat, closed=False, hollow_end=False):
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
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((c0, rings[0][sn], rings[0][s]))
        if hollow_end:
            t_end = (pts[-1] - pts[-2]).normalized()
            up = Vector((0.0, 0.0, 1.0)) if abs(t_end.z) < 0.92 else Vector((1.0, 0.0, 0.0))
            u = t_end.cross(up).normalized()
            v = t_end.cross(u).normalized()
            r_end = radii[-1] if isinstance(radii, (list, tuple)) else radii
            inner_r = r_end * 0.66
            inner_ring = [bm.verts.new(pts[-1] + (u * math.cos(2.0 * math.pi * s / segs) + v * math.sin(2.0 * math.pi * s / segs)) * inner_r) for s in range(segs)]
            deep_ring = [bm.verts.new(pts[-1] - t_end * 0.025 + (u * math.cos(2.0 * math.pi * s / segs) + v * math.sin(2.0 * math.pi * s / segs)) * (inner_r * 0.86)) for s in range(segs)]
            c1 = bm.verts.new(pts[-1] - t_end * 0.026)
            for s in range(segs):
                sn = (s + 1) % segs
                bm.faces.new((rings[-1][s], rings[-1][sn], inner_ring[sn], inner_ring[s]))
                bm.faces.new((inner_ring[s], inner_ring[sn], deep_ring[sn], deep_ring[s]))
                bm.faces.new((deep_ring[s], deep_ring[sn], c1))
        else:
            c1 = bm.verts.new(pts[-1])
            for s in range(segs):
                sn = (s + 1) % segs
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


def plum(u,v,a,b,c,n):
    # Cobalt brushwork, blossoms and a narrow slip line on both faces.
    x=(u*2)%1
    y=v+.003*b
    arm=.431+.24*(x-.45)+.023*sin(x*15)+.046*sin(x*8)
    bark=.015*(1-x)+.004*b
    ink=(.1,.178,.213)
    col=(.322,.518,.469)
    if .146<v<.159 or .172<v<.178 or .796<v<.802:
        col=(.731,.754,.557)
    if .214<x<.777 and abs(y-arm)<bark:
        col=ink
    for sx,ex,ey in ((.273,.356,.537),(.331,.48,.227),(.476,.39,.61),(.552,.594,.614),(.635,.73,.36),(.71,.82,.667)):
        q=(x-sx)/(ex-sx)
        if 0<q<1:
            sy=.431+.24*(sx-.45)+.023*sin(sx*15)+.046*sin(sx*8)
            cy=sy*(1-q)+ey*q+.016*sin(q*pi)
            if abs(y-cy)<.014-.008*q:col=ink
    for i,(cx,cy,r) in enumerate(((.278,.45,.059),(.35,.54,.054),(.38,.32,.071),(.467,.241,.038),(.4,.591,.069),(.421,.495,.04),(.46,.407,.064),(.554,.43,.044),(.597,.612,.068),(.57,.545,.046),(.625,.392,.065),(.714,.373,.043),(.707,.533,.074),(.745,.615,.046),(.819,.664,.039))):
        dx,dy=(x-cx)*1.56,y-cy
        if abs(dx)<r*1.1 and abs(dy)<r*1.1:
            d=hypot(dx,dy)/r
            theta=atan2(dy,dx)+i
            if d<.786+.207*sin(5*theta)+.061*c:
                col=(.975,.867,.734) if i%3 else (.837,.389,.274)
                if d<.165:col=(.817,.52,.191)
                elif d<.55 and cos(9*theta)>.79:col=(.543,.237,.154)
    t=1+.151*a+.047*b+.024*c+.023*n
    return tuple(q*t for q in col), .218+.051*a+.036*b, .08*a+.023*b+.012*n



def build():
    celadon = _pbr_textures(
        "CeladonCharcoalGlaze", (.322,.518,.469), roughness=0.22, metallic=0.02,
        grain_scale=12.0, grain_amp=0.10, streak_x=3.5, streak_y=1.0,
        normal_strength=0.65, coat=0.62, coat_rough=0.12, tex_sz=128, speckle=.126,
    )
    clay = _pbr_textures(
        "RawToastedClay", (0.44, 0.28, 0.18), roughness=0.78, metallic=0.0,
        grain_scale=22.0, grain_amp=0.12, normal_strength=0.75, tex_sz=96, speckle=0.20,
    )
    bamboo = _pbr_textures(
        "NaturalRoastedBamboo", (.699,.461,.193), roughness=0.38, metallic=0.0,
        grain_scale=14.0, grain_amp=0.12, streak_x=4.0, streak_y=0.8,
        normal_strength=0.50, coat=0.28, coat_rough=0.18, tex_sz=96,
    )
    rattan = _pbr_textures(
        "DarkRattanBinding", (0.22, 0.13, 0.08), roughness=0.64, metallic=0.0,
        grain_scale=24.0, grain_amp=0.14, streak_x=4.0, streak_y=1.0,
        normal_strength=0.70, tex_sz=96,
    )
    brass = _pbr_textures(
        "AgedBrushedBrass", (0.76, 0.58, 0.22), roughness=0.28, metallic=0.90,
        grain_scale=18.0, grain_amp=0.08, normal_strength=0.45, coat=0.25, coat_rough=0.18, tex_sz=96,
    )

    # 1. Raw clay foot ring at Z = 0
    _add_lathe("RawClayFootRing", [
        (0.0, 0.0), (0.184, 0.0), (0.194, 0.022), (0.188, 0.044), (0.155, 0.044), (0.0, 0.032),
    ], 36, clay)

    # 2. Wheel-thrown celadon stoneware body
    # 3. Inset lid dome + brass collar + clay finial knob + vent grommet
    _add_lathe("InsetLidDome", [
        (0.0, 0.370), (0.136, 0.370), (0.138, 0.388), (0.118, 0.410),
        (0.072, 0.425), (0.030, 0.431), (0.0, 0.431),
    ], 44, celadon)
    _add_lathe("LidBrassCollar", [
        (0.0, 0.428), (0.032, 0.428), (0.032, 0.439), (0.024, 0.442), (0.0, 0.442),
    ], 28, brass)
    _add_lathe("LidFinialKnob", [
        (0.0, 0.424), (0.022, 0.424), (0.020, 0.444), (0.041, 0.460),
        (0.040, 0.478), (0.024, 0.491), (0.0, 0.491),
    ], 32, clay)
    _add_lathe("LidVentGrommet", [
        (0.0, 0.416), (0.010, 0.416), (0.010, 0.427), (0.006, 0.429), (0.0, 0.429),
    ], 16, brass, loc=(-0.062, 0.0, 0.0))

    # 4. S-curved tapered stoneware pouring spout
    spout_pts = [
        (0.210, 0.0, 0.140), (0.275, 0.0, 0.165), (0.330, 0.0, 0.215),
        (0.375, 0.0, 0.285), (0.410, 0.0, 0.352), (0.434, 0.0, 0.386),
    ]
    spout_rads = [.081,.058,.034,.026,.021,.022]


    # 5. Shoulder lugs, brass clevis brackets, rivets, rattan wrap, and segmented bamboo bail handle
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        _add_bevel_box(
            f"ShoulderLug_{side}", (0.072, 0.046, 0.068),
            loc=(-0.015, sgn * 0.156, 0.372), rot=(sgn * 0.18, 0.0, 0.0),
            bevel=0.012, segs=2, mat=celadon,
        )
        _add_bevel_box(
            f"BrassClevis_{side}", (0.036, 0.048, 0.088),
            loc=(-0.015, sgn * 0.174, 0.412), bevel=0.006, segs=2, mat=brass,
        )
        for r_idx, x_off in ((1, 0.002), (2, -0.032)):
            _add_lathe(f"BrassRivet_{side}{r_idx}", [
                (0.0, -0.006), (0.006, -0.006), (0.006, 0.006), (0.0, 0.006),
            ], 14, brass, loc=(x_off, sgn * 0.182, 0.434), rot=(0.0, math.pi * 0.5, 0.0))

        # Rattan wrap sleeve around lower bamboo ends
        wrap_pts = [
            (-0.015, sgn * 0.182, 0.452),
            (-0.015, sgn * 0.184, 0.480),
            (-0.015, sgn * 0.182, 0.508),
        ]
        _add_tube(f"RattanWrap_{side}", wrap_pts, 0.016, 12, rattan)

    # Segmented bamboo bail arch with natural bamboo nodes
    bail_pts = []
    bail_rads = []
    n_bail = 33
    for i in range(n_bail):
        t = i / (n_bail - 1)
        ang = -.5*math.pi + math.pi*t
        y = .183*math.sin(ang)
        z = .445+.237*math.cos(ang)
        x = -.015
        # Bamboo internode ridges at 4 positions
        bump = 0.0
        for node_t in (0.22, 0.41, 0.59, 0.78):
            d = abs(t - node_t)
            if d < 0.035:
                bump = max(bump, 0.0035 * (1.0 - d / 0.035))
        bail_pts.append((x, y, z))
        bail_rads.append(0.014 + bump)
    _add_tube("BambooBailHandle", bail_pts, bail_rads, 14, bamboo)


    GEO.clear()
    group('Stoneware - underglaze prunus')
    painted=finish('Plum underglaze',(.322,.518,.469),.22,sz=704,coat=.62,strength=.225,paint=plum)
    profile=[(.19,.026),(.216,.046),(.236,.068),(.253,.101),(.264,.135),
             (.268,.171),(.265,.205),(.246,.275),(.226,.312),(.204,.34),
             (.162,.378),(.148,.396),(.134,.394),(.13,.365)]
    loft(painted, [[r*radial(TAU*j/54)+z*Z for j in range(54)] for r,z in profile],repeats=1,vscale=1.98)
    group('Spout - lined stoneware')
    sweep(celadon,spout_pts,spout_rads,20,True)
    drum(rattan,(-.062,0,.429),.004,.004,12)
    group('Handle - seven turns of split binding at each foot')
    for sign in (-1,1):
        start=V((-.015,sign*.183,.452))
        knots=[]
        for j in range(84):
            knots.append(start+.0162*radial(j*TAU/12)+.00066*j*Z)
        cable(bamboo,knots,.00346,6)
    assemble()
    _ground_scene()
