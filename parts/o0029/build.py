"""Tide No. 29 · CC0-1.0
Rebuild with the repository's tools/build_part.py in Blender 5.3. The platter
carries three courses of strobe dots and an original two-tone sleeve motif.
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


# An original small stencil for the record and instrument markings.
GLYPHS = {'T':(31,4,4,4,4,4,4), 'I':(31,4,4,4,4,4,31), 'D':(30,17,17,17,17,17,30),
          'E':(31,16,16,30,16,16,31), 'A':(14,17,17,31,17,17,17), '3':(30,1,1,14,1,1,30),
          '4':(2,6,10,18,31,2,2), '5':(31,16,16,30,1,1,30),
          '2':(30,1,1,14,16,16,31), '9':(14,17,17,15,1,1,14),
          '0':(14,17,17,17,17,17,14), '8':(14,17,17,14,17,17,14), 'L':(16,16,16,16,16,16,31), 'P':(30,17,17,30,16,16,16)}


def letter(x,y,word,width,spacing=2):
    i = floor(x/width+((5+spacing)*len(word)-spacing)*.5)
    j = floor(3.5-y/width)
    if not (0<=i<(5+spacing)*len(word) and 0<=j<7):
        return False
    k = i%(5+spacing)
    return k<5 and (GLYPHS[word[i//(5+spacing)]][j] & (16>>k))


def ink(u,v,a,b,c,n):
    x,y = 2*u-1,2*v-1
    y -= .01
    rad = hypot(x,y)
    dark,coral,linen = (.043,.167,.191),(.941,.315,.134),(.972,.887,.66)
    base = linen
    if hypot(x+.038,y-.148)<.581:
        base = coral
    if y<.089*sin(7*x+.55)+.106*x+.153:
        base = dark
        if .12<y or -.3<y<.006:
            if (y-.062*cos(x*8)+.011*sin(x*27)+.36)%(.084)<.019:
                base = (.118,.509,.491)
    if .316<y<.558 and abs(x)<.46 and letter(x,y-.438,'TIDE',.033):
        base = linen
    if -.555<y<-.309 and letter(x,y+.443,'A',.027):
        base = linen
    if -.777<y<-.62 and letter(x,y+.694,'LP29',.012):
        base = linen
    if abs(y+.412)<.015 and .179<abs(x)<.48:
        base = coral
    if letter(x+.39,y+.509,'33',.011):
        base = linen
    if rad>.91: base=dark
    if .93<rad<.948 or .865<rad<.877: base=coral
    if .891<rad<.905: base=linen
    grain = .038*n+.028*c
    return [k+grain for k in base],.68+.077*b,n*.09


def grooves(u,v,a,b,c,n):
    d = 2*hypot(u-.5,v-.5)
    phi = atan2(v-.5,u-.5)
    lead = d<.356 or d>.979 or any(abs(d-x)<.008 for x in (.462,.567,.689,.844))
    h = sin(TAU*d*78 + phi)
    arc = .5+.5*cos(phi*2+.28)
    light = .061 + .014*h + .014*n + .017*arc
    if lead:
        return (.039,.048,.058),.128+.012*a,.01*n
    return (light*.91,light,light*1.18),.214+.048*h+.013*c,.187*h+.016*n


def lettering(u,v,a,b,c,n):
    # Four lanes of enamel transfer art, sampled on the control plates.
    lane = int(v*4)
    y = v*4 - lane - .5
    x = u-.5
    black,red,iv = (.106,.116,.129),(.945,.274,.113),(.893,.865,.768)
    if lane==0:
        color = black
        if letter(x*4.8-.22,y,'TIDE29',.089):
            color = iv
        if abs(x+.406)<.07 and abs(y-.082*sin(52*x))<.06:
            color=red
        if abs(y)>.41 or abs(x)>.48:
            color = iv
    elif lane==1:
        color=black
        if letter((x+.25)*5.66,y,'33',.102) or letter((x-.25)*5.66,y,'45',.102):
            color=iv
    elif lane==2:
        color = (.802,.818,.829)
        w = y*12.5
        for j in range(-2,3):
            if letter(x-.195,w-j*2.72,str(abs(j*4)),.048):
                color = black
        if abs(w-5.44)<.064 and abs(x+.225)<.139: color=black
        if abs(w+5.44)<.064 and abs(x+.225)<.139: color=black
        if abs(x+.225)<.049 and abs(w-5.44)<.194: color=black
        if abs(w-round(w/.34)*.34)<.045 and abs(w)<5.57 and x<(-.131 if abs(round(w/.34))%4==0 else -.273):
            color=red if abs(w)<.12 else black
    else:
        color=black
        if abs(y-.089*cos(18*x))<.033 or abs(y+.114-.089*cos(18*x))<.033:
            color=red
    return [k+.031*n for k in color],.405+.069*n,.053*n


def transfer(m,c,u,v,lane):
    # Raise the enamel face, with folded edges seated on the panel to prevent
    # depth flicker and disappearing details at a grazing angle.
    lift=u.cross(v).normalized()*.0016
    points=[V(c)+u*dx+v*dy for dx,dy in [(-.5,-.5),(.5,-.5),(.5,.5),(-.5,.5)]]
    loft('Satin graphite',[points,[p+lift for p in points]],end=False,smooth=False)
    emit(m,[p+lift for p in points],[(0,1,2,3)],[[(x,(lane+y)/4) for x,y in ((0,.01),(1,.01),(1,.99),(0,.99))]])


def strobe(u,v,a,b,c,n):
    row = min(2,int(v*3))
    period = (7,8,9)[row]
    x = (u*period+.5*row)%1-.5
    y = (v*3)%1-.5
    r = hypot(x*.94,y)
    if r<(.248,.344,.217)[row]:
        return (.79+.18*y,.82+.18*y,.81+.18*y),.21+n*.016,.65*(.37-r)
    return (.14,.152,.168),.35+n*.032,n*.032


def deck(m, width, depth, h, thick, radius, bevel, cx=0, cy=0):
    # Milled corner rounds, matching bevels at both lips.
    rows=[]
    for dz,off in ((0,bevel),(bevel,0),(thick-bevel,0),(thick,bevel)):
        perimeter=[]
        for j,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
            for k in range(6):
                a=(j+k/5)*pi*.5
                perimeter.append((cx+sx*(width*.5-radius)+(radius-off)*cos(a),
                                  cy+sy*(depth*.5-radius)+(radius-off)*sin(a),dz+h))
        rows.append(perimeter)
    loft(m,rows,smooth=[False,True,False])


def build():
    global SCALE
    SCALE = .323
    MATS.clear()
    GEO.clear()
    w = finish('American walnut',(.456,.227,.108),.39,.016,'wood',384,.21,.59)
    d = finish('Satin graphite',(.191,.19,.207),.401,.33,'cast',192)
    al = finish('Spun aluminium',(.786,.799,.806),.232,.79,'turned',192)
    red = finish('Signal vermilion',(.953,.269,.102),.247,.067,'cast',128,.3)
    iv = finish('Screen printed scales',None,.384,.083,sz=512,paint=lettering)
    dot = finish('Strobe knurling',None,.26,.625,sz=256,paint=strobe)
    lp = finish('Cut lacquer',None,.218,.045,sz=512,coat=.133,strength=.53,paint=grooves)
    art = finish('Tide letterpress',None,.702,sz=384,paint=ink)
    cx,cy = -.16,.029

    group('Chassis - elastomer isolation feet')
    for x in (-.527,.527):
        for y in (-.391,.391):
            turn(d,(x,y,0),[(.078,0),(.086,.01),(.086,.04),(.084,.044),(.085,.064),(.078,.074)],24)
            drum(al,(x,y,.053),.094,.018,24)
            drum(d,(x,y,.0755),.088,.012,24)
    group('Chassis - bookmatched plinth and reveal')
    # One swept cross-section for the entire sandwich rather than four
    # superimposed slabs. The splayed walnut face throws a narrow bevel highlight.
    previous = None
    for m,width,depth,z,rad in [
        (d,1.268,.93,.0815,.052),(d,1.31,.974,.098,.064),
        (d,1.316,.98,.113,.064),(d,1.372,1.034,.116,.047),
        (w,1.387,1.044,.129,.048),(w,1.415,1.07,.213,.056),
        (w,1.395,1.047,.229,.048),(al,1.395,1.047,.243,.048),
        (al,1.374,1.029,.247,.044),(d,1.374,1.029,.258,.044),
        (d,1.352,1.007,.267,.035)]:
        row=[]
        for j,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
            for k in range(7):
                a=(j+k/6)*pi*.5
                row.append((sx*(width*.5-rad)+rad*cos(a),sy*(depth*.5-rad)+rad*sin(a),z))
        if previous:
            loft(m,[previous,row],end=False,smooth=True)
        else:
            emit(m,row,[tuple(reversed(range(len(row))))])
        previous=row
    emit(d,row,[tuple(range(len(row)))])
    for x in (-.63,.62):
        for y in (-.469,.469):
            drum(al,(x,y,.266),.014,.006,14)
            box(d,(x,y,.269),(.018,.004,.002))
    # Rear hinge castings and paired line outputs.
    for x in (-.521,.51):
        box(d,(x,.524,.226),(.116,.063,.108),.007)
        drum(al,(x,.531,.272),.024,.136,16,X)
        box(d,(x,.526,.3),(.098,.048,.053),.006)
    box(d,(0,.533,.172),(.294,.016,.074),.006)
    for x,m in ((-.041,red),(.041,al)):
        drum(m,(x,.551,.172),.024,.038,16,Y)
        drum(al,(x,.571,.172),.018,.024,14,Y)
        drum(d,(x,.583,.172),.01,.004,12,Y)

    group('Rotor - three ranks of timing dots')
    drum(d,(cx,cy,.2805),.437,.027,72)
    turn(al,(cx,cy,0),[(.459,.294),(.476,.305),(.476,.31),(.463,.31),(.463,.342),
                        (.477,.342),(.477,.348),(.463,.356),(.411,.356),(.411,.294)],112,
         closed=True,smooth=[True,True,False,True,False,True,True,False,True,False])
    loft(dot,[[(cx+.474*cos(j*TAU/112),cy+.474*sin(j*TAU/112),z)
                for j in range(112)] for z in (.31,.342)],
         end=False,repeats=16,vscale=1/.032)
    turn(d,(cx,cy,0),[(.451,.356),(.451,.367),(.407,.367),(.407,.356)],
         96,closed=True,smooth=[True,False,True,False])
    group('Playback - a five-band 12 inch LP')
    def under(r):
        return lambda q: (.5+(q.x-cx)/(2*r),.5+(q.y-cy)/(2*r))
    # Press the paper label into a recess at equal height with the recording.
    rings=[[(cx+radius*cos(TAU*j/128),cy+radius*sin(TAU*j/128),z) for j in range(128)]
           for radius,z in ((.462,.367),(.465,.37),(.462,.374),(.153,.374))]
    loft(lp,rings,end=False,smooth=[True,True,False],planar=under(.465))
    emit(lp,rings[0],[tuple(reversed(range(128)))],
         [[under(.465)(V(q)) for q in reversed(rings[0])]])
    emit(art,rings[-1],[tuple(range(128))],[[under(.154)(V(q)) for q in rings[-1]]])
    drum(al,(cx,cy,.392),.012,.052,20,bevel=.002)

    group('Drive - start paddle and quartz speed controls')
    deck(d,.276,.148,.267,.012,.012,.003,-.521,-.414)
    box(al,(-.595,-.411,.289),(.099,.098,.023),.006)
    box(red,(-.595,-.435,.301),(.065,.009,.003))
    for x,m in ((-.472,red),(-.414,d)):
        box(al,(x,-.437,.287),(.047,.056,.018),.004)
        box(m,(x,-.419,.297),(.025,.006,.003))
    box(d,(-.443,-.387,.281),(.119,.028,.005))
    transfer(iv,(-.443,-.387,.2835),.117*X,.024*Y,1)
    box(d,(.468,-.533,.17),(.279,.024,.071),.005)
    transfer(iv,(.468,-.545,.17),.268*X,.056*Z,0)
    # The strobe hood faces the timing band and clears the platter's rotation.
    drum(al,(-.624,-.274,.316),.052,.098,36,bevel=.005)
    drum(d,(-.624,-.274,.379),.054,.028,40,bevel=.003)
    box(red,(-.624,-.306,.395),(.006,.03,.004))
    box(d,(-.587,-.249,.327),(.058,.042,.043),.005,Matrix.Rotation(.58,3,'Z'))
    box(red,(-.562,-.233,.327),(.008,.03,.027),.002,Matrix.Rotation(.58,3,'Z'))
    for j in range(28):
        angle=TAU*j/28
        q=V((-.624,-.274,.379))+.054*(X*cos(angle)+Y*sin(angle))
        box(d,q,(.005,.005,.022),rot=Matrix.Rotation(angle,3,'Z'))

    group('Trim - quartz pitch fader and scale')
    deck(al,.142,.495,.267,.013,.018,.003,.594,-.191)
    box(d,(.596,-.191,.2825),(.023,.416,.005))
    transfer(iv,(.555,-.191,.28),.048*X,.46*Y,2)
    for y in (-.391,.004):
        drum(d,(.639,y,.281),.009,.006,16)
        box(al,(.639,y,.286),(.012,.003,.004))
    box(d,(.595,-.168,.3),(.102,.046,.034),.006)
    box(al,(.595,-.168,.316),(.098,.044,.011),.002)
    box(red,(.595,-.168,.322),(.095,.005,.003))
    drum(red,(.635,-.191,.283),.009,.008,12)
    box(al,(.463,-.389,.278),(.064,.078,.024),.006)
    box(d,(.463,-.389,.29),(.03,.006,.003))

    group('Tonearm - gimbal, cue lever and anti-skate')
    x0,y0,z0 = .46,.272,.471
    drum(d,(x0,y0,.289),.148,.044,48,bevel=.011)
    drum(al,(x0,y0,.319),.132,.016,48)
    drum(d,(x0,y0,.346),.117,.038,40,bevel=.006)
    drum(al,(x0,y0,.374),.081,.018,32)
    drum(d,(x0,y0,.396),.058,.052,28)
    drum(al,(x0,y0,z0),.04,.162,24,X,bevel=.006)
    for sign in (-1,1):
        box(d,(x0+sign*.078,y0,.434),(.035,.068,.141),.009)
        drum(al,(x0+sign*.09,y0,z0),.036,.027,20,X)
        drum(d,(x0+sign*.108,y0,z0),.016,.014,14,X)
        box(al,(x0+sign*.115,y0,z0),(.004,.004,.02))
    for i in range(17):
        a = i*pi/16
        v = V((cos(a),-sin(a),0))
        c = V((x0,y0,.367))
        beam(al,c+v*.087,c+v*(.108 if i%4==0 else .1),.004)
    drum(al,(.587,.122,.307),.048,.084,28,bevel=.005)
    drum(d,(.587,.122,.355),.05,.037,28,bevel=.005)
    box(red,(.587,.094,.374),(.007,.025,.004))
    axle(al,(.57,.206,.299),(.636,.183,.437),.007,9)
    axle(d,(.628,.187,.42),(.649,.177,.467),.013,12)
    drum(d,(.456,.024,.345),.029,.16,18,bevel=.004)
    box(al,(.456,.024,.431),(.074,.027,.023),.005)
    for xx in (.428,.484):
        box(d,(xx,.024,.453),(.013,.026,.051),.003)

    group('Tonearm - rear weight and engraved calibration collar')
    axis=V((.166,.986,0)).normalized()
    c=V((x0,y0,z0))
    axle(d,c,c+.244*axis,.023,24)
    for dist,rad,thick,material in ((.104,.061,.04,d),(.134,.067,.016,al),(.18,.072,.08,al),
                                     (.22,.069,.012,d),(.232,.055,.014,al)):
        drum(material,c+dist*axis,rad,thick,32,axis,.004)
    for i in range(28):
        a=i*TAU/28
        v=Z*cos(a)+V((axis.y,-axis.x,0))*sin(a)
        length=.03 if i%4==0 else .016
        beam(al,c+.088*axis+v*.061,c+(.088+length)*axis+v*.061,.003,.004)

    group('Tonearm - formed tube, finger lift and cartridge')
    # Two tangent-matched cubic bends with a straight locking collar at the pickup.
    def arc(a,b,c,d):
        return [V(a)*(1-t)**3+V(b)*(3*t*(1-t)**2)+V(c)*(3*t*t*(1-t))+V(d)*(t**3)
                for t in [i/12 for i in range(13)]]
    pts=arc((x0,y0,z0),(.409,.001,z0),(.251,.089,z0),(.242,-.067,z0))
    pts+=arc(pts[-1],(.236,-.158,z0),(.251,-.165,z0),(.166,-.214,z0))[1:]
    cable(al,pts,.015,16)
    vec=V((-.855,-.519,0)).normalized()
    ort=V((-vec.y,vec.x,0))
    end=pts[-1]
    axle(al,end+.027*vec,end+.061*vec,.024,20)
    axle(d,end-.004*vec,end+.031*vec,.026,20)
    for i in range(3):
        drum(d,end+(.034+.009*i)*vec,.025,.004,18,vec)
    A=end+.055*vec
    B=end+.164*vec
    R=Matrix.Rotation(atan2(vec.y,vec.x),3,'Z')
    box(d,(A+B)*.5,(.126,.067,.03),.006,R)
    for side in (-1,1):
        for i in range(2):
            drum(al,A+vec*(.039+.038*i)+side*.021*ort+.016*Z,.008,.006,10)
    for off in (-.015,.015):
        box(al,A+vec*.014+off*ort+.016*Z,(.017,.006,.004),rot=R)
    box(red,B-.035*vec-.038*Z,(.076,.061,.051),.007,R)
    box(d,B-.018*vec-.067*Z,(.042,.038,.021),.004,R)
    axle(al,B-.013*vec-.072*Z,B-.097*Z,.0035,7)
    cable(al,[A+.032*vec,A+.04*vec+.04*ort,A+.069*vec+.059*ort+.021*Z,
              A+.085*vec+.095*ort+.029*Z],.006,8)
    # A small lift cylinder rises toward the cueing arm. The PTFE rest
    # is set low because the stylus is lowered onto the lead-in.
    drum(d,(.365,.154,.335),.037,.14,20,bevel=.004)
    drum(al,(.365,.154,.419),.023,.049,20,bevel=.004)
    cable(d,[(.317,.151,.438),(.385,.156,.438),(.455,.177,.438)],.009,10)
    assemble()

