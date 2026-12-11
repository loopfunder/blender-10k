"""Marigold No. 58  ·  CC0-1.0
Rebuild in a clean Blender 5.3 scene. All floral decals, lacquer textures and
thread windings are generated locally from the same deterministic script.
"""

import bpy
from math import pi, sin, cos, sqrt, floor, atan2, hypot
from mathutils import Vector as V, Matrix

TAU = 2*pi
X, Y, Z = V((1,0,0)), V((0,1,0)), V((0,0,1))
MATS, GEO = {}, {}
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
    MATS[name] = mat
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
    return name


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
                mesh.materials.append(MATS[k])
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


def tint(p,q,t):
    a = sat(t)
    return tuple(x+a*(y-x) for x,y in zip(p,q))


def mix(rgb,f):
    return tuple(x*f for x in rgb)


def radial(a):
    return X*cos(a)+Y*sin(a)


def weave(m,rows,uv,reverse=False):
    # Parametric doubly curved surfaces for petals and leaflets.
    pts = [p for row in rows for p in row]
    st = [q for row in uv for q in row]
    n = len(rows[0])
    faces = []
    for i in range(len(rows)-1):
        for j in range(n-1):
            k = i*n+j
            f = (k,k+n,k+n+1,k+1)
            faces.append(f[::-1] if reverse else f)
    emit(m,pts,faces,[[st[k] for k in f] for f in faces],True)


def place(name,at,angle=0,scale=1):
    p = bpy.data.objects.get(name)
    p.location = at
    p.rotation_euler = (0,0,angle)
    p.scale = (scale,scale,scale)


def linked(name,grouping):
    x = bpy.data.objects.get(name)
    for i,(p,a,s) in enumerate(grouping):
        if i==0:
            key = name
        else:
            key = name+' '+str(i+1)
            copy = bpy.data.objects.new(key,x.data)
            bpy.context.scene.collection.objects.link(copy)
        place(key,p,a,s)


def filigree(u,v,a,b,c,n):
    # One repeat of the water-slide transfer. Gold leaf marigolds alternate
    # with twining stems between a pair of fine ruling-pen lines.
    x,y = u-.5, v-.5
    en = (.068,.066,.083)
    foil = (.966,.722,.354)
    pale = (.998,.869,.512)
    red = (.739,.187,.089)
    color = en
    if abs(abs(y)-.315)<.009 or abs(abs(y)-.284)<.004:
        color = foil
    for side in (-1,1):
        q = side*y
        centre = .105+.069*cos(TAU*(x*2+.51))
        if abs(q-centre)<.006: color=foil
        px = (x+.125)%.25-.125
        for tilt in (-1,1):
            u1 = tilt*px
            s = q-.176-.64*u1
            if ((u1-.07)/.065)**2+(s/.019)**2<1:
                color = pale if s>0 else foil
        if (abs(x)-.232)**2+(q-.094)**2<.024**2:
            color = red
    if abs(y)<.05 and abs(x)>.16 and abs(y-.017*sin(8*TAU*x))<.004:
        color=foil
    rad = hypot(x,y)
    t = atan2(y,x)
    if rad<.135+.058*cos(8*t):
        color = foil if sin(8*t)>0 else pale
        if rad<.123+.036*cos(8*t):
            color = red if cos(8*t)>.93 else en
        if rad<.059:
            color = pale
        if rad<.042:
            color = red
        if rad<.021:
            color = foil
    if hypot(abs(x)-.5,y)<.078+.019*cos(6*atan2(y,abs(x)-.5)):
        color=foil
        if hypot(abs(x)-.5,y)<.063: color=en
        if hypot(abs(x)-.5,y)<.042: color=red
        if hypot(abs(x)-.5,y)<.022: color=pale
    stamp = color!=en
    return mix(color,1+.092*a+.05*b+.065*n),.214+.067*b+.085*stamp+.047*n,.032*c+.038*n+.078*stamp


def thread(u,v,a,b,c,n):
    w = (v*68+sin(TAU*u)*1.32+u*4+.244*b)%1
    cross = (v*21-u*3+.094*sin(7*TAU*u)+.085*c)%1
    d = .5-.5*cos(TAU*w)
    if cross<.24: d=.5-.5*cos(TAU*cross/.24)
    col = tint((.38,.019,.052),(.826,.077,.13),.28+d*.62+b*.4+.13*n)
    return col,.521+.116*c,.12*d+.027*n


def vintage(u,v,a,b,c,n):
    # Engine-turned nickel, worn between radial rays.
    x,y = 2*u-1,2*v-1
    r,t = hypot(x,y),atan2(y,x)
    h = .061*cos(24*t+r*19)+.044*c+.031*n
    pale = r<.935 and (abs(r-.86)<.034 or abs(r-.58)<.016)
    dark = .63<r<.81 and abs(sin(12*t))<.136
    s = .42 if dark else .886 if pale else .656
    return mix((.966,.962,.934),s+h),.242+.086*c+.082*n,h


def rounded(width,depth,radius,z,cx=0):
    pts=[]
    for j,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
        for k in range(6):
            a=(j+k/5)*pi/2
            pts.append(V((cx+sx*(width*.5-radius)+radius*cos(a),
                          sy*(depth*.5-radius)+radius*sin(a),z)))
    return pts


def tablet(profile):
    # A continuous shell keeps the inlaid double line flush with the
    # cabinet. The upper face is a single unbroken lacquer panel.
    prev = None
    for m,w,d,r,z in profile:
        row = rounded(w,d,r,z)
        if prev:
            loft(m,[prev,row],end=False,smooth=abs(z-prev[0].z)>.0001,
                 planar=(lambda p:(1.92*(p.x+p.y),3.72*p.z)) if abs(z-prev[0].z)>.0001 else (lambda p:(p.x*2,p.y*2)))
        else:
            emit(m,row,[tuple(reversed(range(len(row))))])
        prev=row
    emit(m,row,[tuple(range(len(row)))])


def oak(u,v,a,b,c,n):
    # Open grain and rays under the last coat of shellac.
    w = v+.043*a+.006*sin(TAU*2*u)+.011*b
    early = sin(39*TAU*w+2.3*cos(9*TAU*w)+b)
    pore = sat((cloud(u,w,38,131)-.261)*6)
    ray = sat((cloud(u,w,83,38)-.377)*9)
    col = tint((.359,.157,.067),(.562,.321,.148),.45+.57*a+.201*early+.32*b+.147*c-.57*pore+.32*ray)
    return mix(col,1+.058*n),.3+.092*b+.069*pore+.025*n,.017*n-.17*pore+.052*ray


def cabinet(wood,black,gold,silver):
    group('Cabinet - turned oak plinth')
    tablet([(wood,1.267,.65,.051,0),(wood,1.288,.666,.062,.014),
            (wood,1.288,.666,.062,.032),(wood,1.246,.626,.044,.045),
            (black,1.241,.62,.044,.049),(wood,1.228,.615,.045,.055),
            (wood,1.228,.615,.045,.066),(gold,1.228,.615,.045,.068),
            (black,1.228,.615,.045,.074),(gold,1.228,.615,.045,.076),
            (wood,1.228,.615,.045,.128),(gold,1.228,.615,.045,.13),
            (black,1.228,.615,.045,.136),(gold,1.228,.615,.045,.138),
            (wood,1.228,.615,.045,.142),(wood,1.256,.646,.05,.15),
            (wood,1.274,.66,.058,.166),(wood,1.258,.646,.05,.178)])
    group('Cabinet - lock plate and side hinges')
    box(gold,(.0,-.311,.099),(.123,.015,.077),.007)
    drum(black,(0,-.32,.109),.012,.004,10,Y)
    box(black,(0,-.32,.094),(.009,.004,.026))
    for side in (-1,1):
        drum(gold,(side*.047,-.321,.098),.006,.008,10,Y,.001)
        box(black,(side*.047,-.325,.098),(.009,.002,.003))
        oval(gold,(side*.077,-.307,.098),(.022,.011,.022),10,5)
        drum(black,(side*.077,-.319,.098),.008,.008,10,Y,.002)
        box(gold,(side*.398,.306,.12),(.115,.014,.102),.007)
        drum(gold,(side*.398,.32,.155),.012,.122,12,X,.003)
        for k in (-1,1):
            drum(black,(side*.398+k*.035,.317,.096),.006,.008,8,Y)
    group('Bed - lacquer deck and collar')
    tablet([(black,1.161,.53,.056,.174),(black,1.181,.551,.062,.189),
            (black,1.181,.551,.062,.203),(black,1.146,.518,.049,.216),
            (black,1.117,.489,.056,.216),(gold,1.104,.476,.0495,.216),
            (black,1.086,.458,.049,.216),(gold,1.079,.451,.0455,.216),
            (black,1.065,.438,.041,.216)])
    # A centred lozenge with a spray of small gilded leaves in each corner.
    for sx in (-1,1):
        for sy in (-1,1):
            c=V((sx*.493,sy*.179,.2164))
            drum(gold,c,.016,.004,12)
            for j in range(5):
                a = (pi/2)*j/4
                d=V((-sx*cos(a),-sy*sin(a),0))
                v=Z.cross(d)
                points=[c+.015*d,c+.037*d-.008*v,c+(.059+.021*int(j%2==0))*d,c+.037*d+.008*v]
                emit(gold,points+[c+.041*d+Z*.006],[(k,(k+1)%4,4) for k in range(4)])
    group('Bed - sliding shuttle cover and feed dogs')
    box(silver,(-.48,0,.218),(.124,.267,.009),.004)
    drum(silver,(-.376,-.018,.217),.106,.01,40,Z,.003)
    for x in (-.412,-.382):
        box(black,(x,-.024,.223),(.013,.098,.004))
        for i in range(9):
            box(silver,(x,-.065+.01*i,.225),(.01,.005,.005))
    for x,y in ((-.501,.101),(-.501,-.101),(-.303,-.021),(-.376,.062)):
        drum(black,(x,y,.222),.011,.005,12)
        drum(silver,(x,y,.225),.008,.004,12)
        box(black,(x,y,.227),(.012,.003,.002))


def harp(black,gold,decal):
    group('Arm - marigold transfer and ogee pillar')
    # Build a smooth, tapered oval section along the changing casting axis.
    # The inside shoulder rises steeply and the outside backs onto the wheel.
    profile=[(.31,.209,0,.196,.191),(.31,.222,0,.201,.198),
             (.31,.241,0,.193,.191),(.307,.265,.02,.167,.16),
             (.306,.289,.034,.158,.144),(.308,.352,.067,.141,.117),
             (.31,.422,.113,.133,.106),(.307,.488,.181,.133,.104),
             (.296,.548,.331,.137,.106),(.271,.587,.617,.14,.108),
             (.223,.624,.997,.131,.104),(.169,.646,1.315,.106,.097),
             (.105,.655,1.504,.089,.084),(.041,.656,1.578,.08,.078),
             (-.064,.654,1.6,.073,.073),(-.181,.651,1.566,.076,.075),
             (-.263,.651,1.538,.081,.079),(-.318,.652,1.55,.096,.09),
             (-.381,.654,1.571,.096,.092)]
    n=40
    pts,uv,faces=[],[],[]
    arc=0
    for i,(x,z,a,w,d) in enumerate(profile):
        centre = V((x,0,z))
        if i: arc+=(centre-last).length
        last=centre
        normal=-X*cos(a)-Z*sin(a)
        for j in range(n+1):
            t=TAU*j/n
            pts.append(centre+d*Y*cos(t)+w*normal*sin(t))
            uv.append((arc*3.66,.5+2*j/n))
        if i:
            for j in range(n):
                k = (n+1)*(i-1)+j
                faces.append((k,k+1,k+n+2,k+n+1))
    emit(decal,pts,faces,[[uv[j] for j in f] for f in faces],True)
    emit(black,pts[:n],[tuple(reversed(range(n)))])
    emit(black,pts[-n-1:-1],[tuple(range(n))])
    turn(black,(.31,0,0),[(.203,.205),(.207,.223),(.206,.234),(.192,.247)],44)
    halo(gold,(.31,0,.232),.205,.004,44)
    # Stripes follow the curved shoulder continuously, avoiding a straight chord.
    for j in (4,16,24,36):
        cable(gold,[pts[i*(n+1)+j] for i in range(len(profile))],.0028,5)
    group('Arm - front dial and stitch lever')
    c=V((.319,-.121,.415))
    turn(gold,c,[(.059,-.047),(.064,-.005),(.057,.006),(.05,.007)],28,-Y)
    drum(black,c-Y*.006,.049,.008,24,-Y)
    halo(gold,c-Y*.012,.039,.0028,22,-Y,5)
    for j in range(6):
        a=TAU*j/6
        oval(gold,c-Y*.013+.02*(X*sin(a)+Z*cos(a)),(.006,.005,.014),7,3,Matrix.Rotation(a,3,'Y'))
    drum(gold,c-Y*.015,.009,.007,12,Y)
    box(gold,(.393,-.094,.447),(.037,.019,.141),.007)
    box(black,(.393,-.106,.447),(.013,.011,.119),.002)
    drum(gold,(.393,-.129,.458),.009,.052,12,Y)
    drum(black,(.393,-.159,.458),.024,.019,20,Y,.004)


def handwheel(black,gold,silver,engraved):
    group('Drive - balance wheel and grooved rim')
    origin=V((0,0,.656))
    turn(black,origin,[(.046,.241),(.048,.313),(.056,.349),(.072,.371),(.08,.382),(.078,.393),(.066,.422),
                       (.066,.451),(.061,.465)],36,X)
    drum(gold,origin+X*.397,.078,.012,32,X,.003)
    drum(gold,origin+X*.356,.063,.007,32,X,.002)
    drum(silver,origin+X*.455,.047,.081,32,X,.003)
    turn(black,origin,[(.049,.451),(.073,.472),(.074,.52),(.043,.539)],28,X)
    turn(black,origin,[(.191,.446),(.205,.435),(.214,.436),(.217,.454),(.209,.467),
                       (.219,.48),(.224,.5),(.222,.524),(.211,.534),(.194,.534),(.187,.526)],
         48,X,True)
    halo(gold,origin+X*.534,.204,.0038,44,X)
    turn(silver,origin,[(.216,.494),(.226,.491),(.226,.516),(.216,.514)],48,X,True)
    for j in range(8):
        q=TAU*j/8
        v=Y*cos(q)+Z*sin(q)
        u=X.cross(v)
        path=[origin+X*.492+v*.044,origin+X*.494+v*.084+u*.013,
              origin+X*.496+v*.149+u*.024,origin+X*.495+v*.188+u*.018,
              origin+X*.494+v*.207+u*.014]
        cable(black,path,[.029,.018,.012,.018,.024],9)
    group('Drive - stop motion thumbwheel')
    turn(engraved,origin,[(.046,.522),(.059,.534),(.061,.561),(.054,.568)],32,X,
         planar=lambda p:(.5+p.y/.124,.5+(p.z-.656)/.124))
    drum(gold,origin+.57*X,.024,.013,24,X,.003)
    box(black,origin+.577*X,(.003,.031,.004))
    for i in range(22):
        a=TAU*i/22
        q=Y*cos(a)+Z*sin(a)
        box(silver,origin+.548*X+.061*q,(.017,.006,.004),rot=Matrix.Rotation(a,3,'X'))
    # Bobbin winder on its own pivot block, with rubber tyre touching the rim.
    group('Drive - pivoting bobbin winder')
    base=V((.392,-.081,.566))
    top=V((.424,-.156,.455))
    beam(black,base,top,.047,.035,.008)
    drum(gold,base,.035,.044,20,Y,.004)
    drum(silver,top+.047*X,.009,.182,16,X)
    drum(black,top+.074*X,.039,.029,22,X,.003)
    drum(silver,top+.11*X,.013,.055,16,X)
    for t in (.095,.132):
        drum(gold,top+t*X,.03,.008,20,X,.002)


def head(black,gold,silver,engraved):
    group('Needle head - fluted casting and keeper plate')
    turn(black,(-.394,0,0),[(.081,.443),(.097,.459),(.092,.497),
         (.101,.542),(.121,.605),(.126,.694),(.119,.744),(.102,.79),(.079,.813),
         (.059,.819)],40)
    for z,r in ((.462,.096),(.486,.093),(.774,.109)):
        halo(gold,(-.394,0,z),r,.0035,32)
    # Curved recessed face plate. Fine ray engraving laid flat on the end.
    c=V((0,0,.64))
    rows=[]
    for x,w,h in ((-.46,.078,.142),(-.491,.091,.159),(-.518,.089,.154),(-.525,.079,.148)):
        rows.append([c+X*x+Y*(w*cos(TAU*j/28))-Z*(h*sin(TAU*j/28)) for j in range(28)])
    loft(engraved,rows,planar=lambda p:(.5+p.y/.18,.5+(p.z-.64)/.309))
    for z in (.528,.751):
        drum(gold,(-.528,0,z),.013,.012,12,-X,.002)
        box(black,(-.535,0,z),(.003,.018,.004))
    for side in (-1,1):
        x=-.394+side*.041
        turn(silver,(x,0,0),[(.019,.806),(.022,.837),(.015,.846),
             (.015,.867),(.011,.876)],16)
        drum(black,(x,0,.861),.017,.009,16,Z,.002)
    # A small pierced rosette on the return side of the needle housing.
    group('Needle head - rosette vent')
    c=V((-.394,.122,.644))
    drum(gold,c,.066,.014,26,Y,.003)
    drum(black,c+Y*.011,.058,.009,24,Y)
    for i in range(8):
        a=TAU*i/8
        oval(gold,c+.016*Y+.034*(X*sin(a)+Z*cos(a)),(.009,.005,.021),7,3,Matrix.Rotation(a,3,'Y'))
    drum(gold,c+.019*Y,.017,.014,16,Y,.003)
    group('Needle head - presser, needle and thumb screw')
    for i,(x,z) in enumerate(((-.348,.258),(-.397,.31))):
        turn(silver,(x,-.024,0),[(.014,z),(.014,.409),(.023,.416),
                                 (.023,.445),(.021,.463)],20)
    # Split toe with an upturned tip clears the line of feed.
    box(silver,(-.349,-.024,.25),(.042,.026,.05),.004)
    beam(silver,(-.348,-.024,.267),(-.368,.019,.243),.021,.024,.003)
    box(silver,(-.387,.018,.239),(.068,.023,.021),.005)
    for x in (-.409,-.385):
        line=[(.025,.235),(.017,.233),(-.041,.233),(-.064,.233),(-.076,.236),
              (-.083,.241),(-.089,.248)]
        rows = [[(x+dx,y,z+dz) for dx,dz in ((.009,-.004),(.009,.004),(.007,.006),(-.007,.006),
                 (-.009,.004),(-.009,-.004),(-.007,-.006),(.007,-.006))] for y,z in line]
        loft(silver,rows)
    box(black,(-.397,-.024,.223),(.01,.016,.004))
    turn(silver,(-.397,-.024,0),[(.002,.224),(.0034,.248),(.004,.294),
                 (.008,.296),(.009,.34)],12)
    box(black,(-.398,-.024,.326),(.043,.044,.036),.006)
    drum(silver,(-.424,-.024,.326),.012,.04,14,X)
    drum(gold,(-.443,-.024,.326),.018,.015,16,-X,.003)
    box(black,(-.451,-.024,.326),(.003,.024,.004))
    cable(silver,[(-.361,.034,.536),(-.342,.125,.56),(-.322,.15,.543),(-.32,.17,.525)],.012,8)
    oval(black,(-.32,.166,.527),(.033,.034,.014),10,5)


def tension(black,gold,silver,engraved):
    group('Needle head - tensioner and take up')
    c=V((-.376,0,.61))
    turn(black,c,[(.052,.078),(.063,.126),(.057,.133),(.029,.141),(.029,.206)],24,-Y)
    for y in (-.139,-.155):
        drum(silver,c+y*Y,.048,.011,24,Y,.003)
    drum(gold,c-Y*.174,.031,.018,20,Y,.003)
    turn(engraved,c,[(.034,.183),(.041,.187),(.042,.215),(.037,.22)],28,-Y,
         planar=lambda p:(.5+(p.x+.376)/.085,.5+(p.z-.61)/.085))
    for j in range(20):
        a=TAU*j/20
        box(black,c+radial(0)*(.042*cos(a))+Z*(.042*sin(a))-Y*.2,
            (.004,.013,.004),rot=Matrix.Rotation(-a,3,'Y'))
    drum(silver,c-Y*.221,.014,.012,18,-Y,.002)
    box(black,c-Y*.227,(.02,.003,.003))
    beam(silver,(-.447,-.068,.687),(-.451,-.147,.753),.022,.012,.003)
    halo(gold,(-.451,-.145,.765),.015,.005,16,Y)
    for x,y,z in [(-.261,-.074,.768),(-.427,-.106,.488),(-.418,-.054,.355)]:
        halo(gold,(x,y,z),.009,.003,13,Y)
        axle(silver,(x,y,z-.009),(x,y+.048,z-(.062 if z>.65 else .021)),.005,9)


def winding(wood,black,gold,silver,ruby):
    group('Spool - cross wound vermilion silk')
    turn(black,(.236,0,0),[(.036,.693),(.048,.724),(.045,.748),(.036,.756)],24)
    drum(silver,(.236,0,.843),.009,.186,16)
    turn(wood,(.236,0,0),[(.052,.755),(.063,.761),(.063,.773),(.032,.784),
                         (.032,.876),(.063,.886),(.063,.901),(.049,.905)],32)
    turn(ruby,(.236,0,0),[(.044,.775),(.057,.783),(.056,.873),(.051,.883)],40)
    for z in (.768,.893):
        halo(gold,(.236,0,z),.063,.0023,32)
    drum(gold,(.236,0,.911),.019,.014,20,Z,.003)
    turn(black,(-.262,-.021,0),[(.018,.715),(.027,.73),(.017,.741)],16)
    # Silk leaves the front of the spool, passes under the tension discs,
    # over the take-up eye, through two keepers and down to the needle.
    cable(ruby,[(.245,-.055,.852),(-.261,-.074,.768),(-.334,-.148,.622),
                (-.336,-.148,.589),(-.355,-.148,.573),(-.385,-.148,.57),
                (-.409,-.148,.588),(-.451,-.145,.765),(-.469,-.134,.739),
                (-.427,-.106,.488),(-.418,-.054,.355),(-.397,-.027,.244),
                (-.397,-.024,.229),(-.397,-.07,.224),(-.398,-.097,.224),(-.377,-.111,.224)],.0017,7)


def build():
    global SCALE
    SCALE=.386
    MATS.clear()
    GEO.clear()
    wood=finish('Shellacked oak',None,.317,.018,sz=384,coat=.213,strength=.361,paint=oak)
    black=finish('Japanned iron',(.079,.077,.094),.236,.207,'cast',192,.437,.107)
    gold=finish('Gilt edge',(.953,.702,.324),.273,.796,'turned',192)
    silver=finish('Nickel steel',(.786,.8,.782),.241,.821,'turned',192)
    ruby=finish('Ruby silk',None,.49,sz=256,paint=thread)
    stamp=finish('Marigold transfer',None,.224,.334,sz=512,coat=.32,strength=.18,paint=filigree)
    etched=finish('Guilloche',None,.271,.815,sz=192,paint=vintage)
    cabinet(wood,black,gold,silver)
    harp(black,gold,stamp)
    handwheel(black,gold,silver,etched)
    head(black,gold,silver,etched)
    tension(black,gold,silver,etched)
    winding(wood,black,gold,silver,ruby)
    assemble()
