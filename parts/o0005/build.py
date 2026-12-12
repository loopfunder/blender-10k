"""Deterministic Blender 5.3.0 builder for o0005: Terracotta Bonsai Planter."""

import math
import bmesh
import bpy
from mathutils import Vector, noise


def _pbr_textures(name, base_rgb, roughness, metallic, grain_scale=14.0,
                  grain_amp=0.10, streak_x=1.0, streak_y=1.0,
                  normal_strength=0.55, coat=0.0, coat_rough=0.14, tex_sz=96):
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
            orm_px[idx + 1] = max(0.04, min(0.98, roughness + val * 0.09))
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


def _add_bevel_box(name, size, loc, bevel=0.010, segs=2, mat=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs, affect="EDGES", clamp_overlap=True)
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


def tint(p,q,t):
    a = sat(t)
    return tuple(x+a*(y-x) for x,y in zip(p,q))


def radial(a):
    return X*cos(a)+Y*sin(a)


def weathered(u,v,a,b,c,n):
    w=u+.036*a+.019*b
    gap=sat(6*(cloud(w,v,47,6)-.173+.131*c))
    grain=cloud(w,v,91,11)
    x=.52+.86*a+.51*b+.23*grain-.59*gap+.174*n
    return tint((.139,.078,.047),(.461,.317,.175),x),.749+.118*n,.391*grain-.513*gap+.11*c



def build():
    terra = _pbr_textures(
        "GlazedTerracotta", (0.58, 0.24, 0.14), roughness=0.28, metallic=0.0,
        grain_scale=14.0, grain_amp=0.10, normal_strength=0.45, coat=0.52, coat_rough=0.12, tex_sz=96,
    )
    moss = _pbr_textures(
        "MossSoil", (.252,.387,.103), roughness=0.86, metallic=0.0,
        grain_scale=28.0, grain_amp=0.16, normal_strength=0.75, tex_sz=96,
    )
    foliage = _pbr_textures(
        "PineFoliage", (.085,.257,.146), roughness=0.68, metallic=0.0,
        grain_scale=32.0, grain_amp=0.16, normal_strength=0.70, coat=0.15, coat_rough=0.35, tex_sz=96,
    )
    stone = _pbr_textures(
        "RiverStone", (0.34, 0.33, 0.31), roughness=0.64, metallic=0.02,
        grain_scale=18.0, grain_amp=0.12, normal_strength=0.55, tex_sz=64,
    )

    _add_lathe("BonsaiPot", [
        (0.0, 0.04), (0.34, 0.04), (0.40, 0.12), (0.43, 0.24),
        (0.445, 0.246), (.453, .259), (.449,.277), (.438,.282), (.4,.282), (0.37, 0.22), (0.0, 0.22),
    ], 48, terra)
    for i in range(4):
        a = math.pi * 0.25 + i * math.pi * 0.5
        _add_bevel_box(f"PotFoot_{i}", (0.09, 0.09, 0.06), loc=(0.28 * math.cos(a), 0.28 * math.sin(a), 0.03), bevel=0.01, segs=2, mat=terra)

    _add_sphere("MossMound", 0.39, 36, 18, loc=(0.0, 0.0, 0.21), scale=(1.0, 1.0, 0.22), mat=moss)
    for i, (rx, ry, sc) in enumerate(((0.18, 0.16, (0.07, 0.05, 0.04)), (-0.21, 0.11, (0.06, 0.05, 0.035)), (0.14, -0.20, (0.05, 0.04, 0.03)))):
        _add_sphere(f"RiverStone_{i}", 1.0, 16, 10, loc=(rx, ry, 0.27), scale=sc, mat=stone)

    trunk = [
        (0.0, 0.0, 0.22), (0.04, 0.02, 0.34), (0.10, -0.04, 0.48),
        (0.05, -0.06, 0.64), (-0.06, 0.02, 0.78), (-0.02, 0.05, 0.94), (0.04, 0.01, 1.08),
    ]
    branches = [
        ([(0.08, -0.04, 0.50), (0.20, -0.09, 0.54), (0.31, -0.12, 0.58)], (0.32, -0.12, 0.63), (0.22, 0.18, 0.09)),
        ([(0.01, -0.03, 0.68), (-0.16, -0.10, 0.72), (-0.30, -0.14, 0.76)], (-0.31, -0.14, 0.81), (0.22, 0.18, 0.09)),
        ([(-0.04, 0.03, 0.84), (0.14, 0.14, 0.88), (0.25, 0.20, 0.91)], (0.26, 0.20, 0.96), (0.20, 0.16, 0.08)),
        ([(-0.01, 0.04, 0.96), (-0.14, 0.14, 1.00)], (-0.14, 0.14, 1.05), (0.19, 0.16, 0.08)),
    ]

    GEO.clear()
    bark=finish('Weathered pine',None,.737,sz=192,paint=weathered,strength=.686)

    candle=finish('Spring needles',(.327,.513,.134),.611,sz=128)
    pine=finish('Needle green',(.147,.374,.161),.536,sz=128)
    oxide=finish('Iron slip',(.218,.091,.047),.393,sz=128,coat=.334)
    group('Tray - incised slip bands')
    for h,r in ((.098,.385),(.222,.427),(.269,.452)):
        halo(oxide,(0,0,h),r,.006,40,Z,5)
    group('Tree - exposed surface roots and bark')
    for j in range(9):
        a=TAU*(j+.382*seed(j,16))/9
        d=radial(a)
        cable(bark,[(.037,.015,.352),.087*d+Z*.303,
                    .154*radial(a+.2)+Z*.282,(.186+.083*seed(j,318))*d+Z*.263],
              [.026,.022,.017,.004],7)
        if j%3!=1:
            for k in range(4):
                q=(.256+.081*seed(j,k))*radial(a+.152*k)
                r=.027+.026*seed(k,j)
                oval(moss,q+Z*.257,(r,.83*r,.024+.012*seed(j,k)),7,3)
    # Round the inside and outside of each bend with a non-uniform spline.
    def gnarled(points,radii):
        pts=[V(p) for p in points]
        axis,sizes=[],[]
        for k in range(len(points)-1):
            a,b=pts[k],pts[k+1]
            u=(b-pts[max(k-1,0)])*.5
            v=(pts[min(k+2,len(pts)-1)]-a)*.5
            for j in range(4):
                t=j*.25
                axis.append(a+(b-a)*t*t*(3-2*t)+t*(1-t)*((1-t)*u-t*v))
                sizes.append((radii[k]*(1-t)+radii[k+1]*t)*(1+.064*sin(k*3.746+j)))
        cable(bark,axis+[pts[-1]],sizes+[radii[-1]],11)
    gnarled(trunk,[.079,.069,.059,.051,.042,.032,.022])
    for i,(bpts,pad_loc,pad_scale) in enumerate(branches):
        gnarled(bpts,[.032-.003*i]*(len(bpts)-1)+[.014])
    for j in range(4):
        angle=TAU*j/4
        line=[V(p)+r*radial(angle+i*.843) for i,(p,r) in enumerate(
              zip(trunk,[.073,.061,.052,.044,.036,.029,.018]))]
        cable(bark,line,[.015,.014,.013,.01,.01,.009,.007],6)
    for i,(points,centre,size) in enumerate(branches):
        d=(V(centre)-V(points[0])).normalized()
        root=V(points[0])
        b=V(points[1])
        side=Z.cross(d)
        for sign in (-1,1):
            tip=V(centre)+side*(.081*sign)-Z*.037
            cable(bark,[b,tip-.032*d+Z*.008,tip],[.011,.009,.004],6)
        oval(bark,root+.031*d,(.028,.023,.033),10,5)
    # Five layered pads retain the original silhouette. A fan of branchlets
    # supports a shaded core and individually tapered pine needles.
    crowns=branches+[([trunk[-1]],(.035,.015,1.126),(.247,.214,.103))]
    for idx,(bpts,pad,size) in enumerate(crowns):
        group('Needles - layered spray '+str(idx+1))
        base=V(bpts[-1])
        for j in range(8):
            a=TAU*j/8+seed(j,idx)*.3
            d=V((size[0]*cos(a),size[1]*sin(a),0))
            crotch=base+d*.406+Z*.023
            tip=V(pad)+d*(.691+.1*seed(j,71))+Z*(.027*seed(j,idx)-.03)
            cable(bark,[base,crotch,tip],[.014,.011,.005],5)
            # Basal needles angle below the branch tips and overlap the interior.
            for i in range(12):
                q=crotch.lerp(tip,.066+.058*i)
                u=radial(i*2.4+a)
                v=.014*Z.cross(u)
                h=q+u*(.057+.026*seed(i,idx))+Z*(.03*seed(i,j)-.023)
                emit(foliage,[q,h*.49+q*.51+v,h,h*.49+q*.51-v],[(0,1,2,3)],smooth=True)
            for k in range(3):
                u=k/2
                bud=crotch.lerp(tip,u)
                for i in range(31):
                    a0=i*2.39996+.842*j
                    v=radial(a0)
                    r=.055+.029*seed(i+idx*18,j*7+k)
                    tip1=bud+r*(v*(.98+.26*sin(i))+Z*(.061+.91*seed(j*5+i,idx*12+k)))
                    m=candle if i%12==0 else (pine if i%3 else foliage)
                    n=Z.cross(v)*.0059
                    knee=bud.lerp(tip1,.423)+v*.009
                    emit(m,[bud-n*.137,bud+n*.137,knee+n,knee-n,tip1],
                         [(0,1,2,3),(3,2,4)],smooth=True)
    assemble()
    _ground_scene()
