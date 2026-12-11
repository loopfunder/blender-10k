"""No. 88, Night Mail · CC0-1.0
Blender 5.3 model, in metres. Rebuild with tools/build_part.py from the repository.
Two pairs of leading and two pairs of coupled drivers on a short display track.
Front is +X. Working gear is mirrored with the cranks quartered.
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
    turn(m,a,profile,n,b-a,smooth=(n>6))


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
    if 0 < ch <= .006:
        # Small milled pieces need a chamfer only on the four lengthwise edges.
        radius = cut
        rows=[]
        for z in (-h,h):
            row=[]
            for xx,yy in ((a,b-radius),(a-radius,b),(-a+radius,b),(-a,b-radius),
                          (-a,-b+radius),(-a+radius,-b),(a-radius,-b),(a,-b+radius)):
                pt=V((xx,yy,z))
                row.append(c+(rot@pt if rot else pt))
            rows.append(row)
        loft(m,rows,smooth=False)
        return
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


def build():
    MATS.clear()
    GEO.clear()
    g = finish('Brunswick green lacquer',(.135,.338,.256),.276,.205,coat=.32)
    r = finish('Oxblood enamel',(.615,.143,.087),.33,.175,coat=.26)
    w = finish('Hand rubbed walnut',(.423,.232,.132),.39,.015,'wood',256,.22,.55)
    b = finish('Planished brass',(.954,.706,.36),.228,.767,'turned',192)
    d = finish('Graphite iron',(.206,.218,.226),.46,.45,'cast',128,0,.61)
    s = finish('Hardened steel',(.67,.682,.69),.26,.79,'turned',192)
    t = finish('Drawn copper',(.88,.451,.233),.25,.71,'turned')
    p = finish('Porcelain white',(.988,.887,.65),.224,0,coat=.26)

    # Broad bevels on the miniature railway bed, timber ties and a brass pin line.
    group('Track - polished walnut plinth')
    box(w,(0,0,.033),(2.564,.892,.066),.014)
    box(d,(0,0,.068),(2.526,.852,.023),.007)
    for side in (-1,1):
        box(b,(0,side*.446,.036),(2.53,.0038,.007))
    # All twelve sleepers use the same milled billet.
    instances={}
    group('Sleeper')
    instances[GROUP] = [V((j*.21,0,0)) for j in range(1,12)]
    x = -5.5*.21
    box(w,(x,0,.092),(.118,.718,.031),.004)
    for side in (-1,1):
        box(d,(x,side*.244,.111),(.082,.111,.013))
        drum(b,(x,side*.286,.120),.008,.012,6)
    group('Track - rolled rails')
    for side in (-1,1):
        for z,width,h in [(.115,.067,.009),(.128,.020,.021),(.142,.039,.014)]:
            box(s,(0,side*.244,z),(2.508,width,h))

    group('Undercarriage - bolsters and motion frame')
    for side in (-1,1):
        box(d,(-.231,side*.155,.441),(1.783,.069,.13),.007)
        box(r,(.691,side*.139,.309),(.65,.064,.071),.005)
        for x in (.447,.841):
            box(d,(x,side*.177,.323),(.094,.084,.094),.009)
        box(d,(-.057,side*.266,.669),(2.07,.17,.033),.005)
        box(b,(-.055,side*.351,.669),(2.038,.006,.015))
    box(d,(.65,0,.387),(.54,.305,.115),.013)
    box(d,(-.886,0,.574),(.566,.375,.166),.015)
    box(r,(-1.13,0,.588),(.098,.737,.135),.007)
    box(d,(.272,0,.552),(.25,.398,.211),.02)
    box(d,(.69,0,.521),(.225,.316,.174),.013)
    box(d,(-.246,0,.528),(.97,.296,.159),.013)
    # Separate bearing blocks carry each axle beneath the running board.
    for side in (-1,1):
        for x in (-.833,-.266):
            box(d,(x,side*.145,.397),(.134,.117,.141),.005)
            box(s,(x,side*.187,.417),(.093,.033,.079),.004)

    # Locomotive wheels are hollow. The flange is on the gauge side of the tyre.
    for driven,x in ((True,-.833),(False,.447)):
        group('Coupled axle' if driven else 'Pilot truck axle')
        instances[GROUP] = [X*(.567 if driven else .394)]
        R = .244 if driven else .137
        h = .149+R
        seg = 48 if driven else 32
        axle(d,(x,-.277,h),(x,.277,h),.037 if driven else .024,16)
        for side in (-1,1):
            axis = Y*side
            c = V((x,side*.244,h))
            H = .059 if driven else .036
            # The turned rim profile includes the flange, tread and chamfer.
            turn(s,c,[(R+.012,-.036),(R+.012,-.023),(R,-.020),
                      (R,.020),(R-.005,.028),(R-.018,.028),(R-.018,-.036)],
                 seg,axis,True,[True,False,True,True,False,True,False])
            turn(r,c,[(R-.018,-.024),(R-.018,.032),(R-.033,.032),(R-.033,-.024)],
                 seg,axis,True,[True,False,True,False])
            drum(r,c,H,.079,20,axis,.005)
            for j in range(14 if driven else 9):
                a = TAU*j/(14 if driven else 9)
                v = cos(a)*X+sin(a)*Z
                # Flat-profile spokes are deeper than they are wide.
                wide = .019 if driven else .012
                beam(r,c+v*(H*.82),c+v*(R-.025),wide,.032)
            drum(b,c+.043*axis,H*.73,.018,20,axis)
            drum(d,c+.054*axis,H*.47,.012,8,axis)
            if driven:
                a = -.83+pi*.5*(side>0)
                crank = c+(cos(a)*X+sin(a)*Z)*.105
                beam(r,c+.033*axis,crank+.033*axis,.049,.031)
                drum(r,crank+.037*axis,.043,.036,20,axis)
                drum(s,crank+.071*axis,.018,.083,16,axis)
                drum(b,crank+.116*axis,.03,.022,16,axis,.004)
                drum(d,crank+.131*axis,.017,.012,6,axis)
                # Crescent cast counterbalance on the side opposite the crank pin.
                crescent = []
                for j in range(14):
                    q = a+pi+1.63*(j/13-.5)
                    crescent.append(c+(cos(q)*X+sin(q)*Z)*.216)
                # Reverse on the +Y side because X cross Z is -Y.
                if side>0:
                    crescent.reverse()
                loft(r,[[v+ax0*axis for v in crescent] for ax0 in (-.016,.024)],smooth=False)
                for j in (-1,0,1):
                    q = a+pi+j*.42
                    drum(d,c+(cos(q)*X+sin(q)*Z)*.189+axis*.027,.008,.009,8,axis)
            else:
                drum(b,c+.06*axis,.016,.009,12,axis)

    group('Valve gear - quartered side rods and crossheads')
    for side in (-1,1):
        ax = Y*side
        a = -.83+pi*.5*(side>0)
        q = (cos(a)*X+sin(a)*Z)*.105
        rear = V((-.833,0,.393))+q+.309*ax
        lead = V((-.266,0,.393))+q+.309*ax
        beam(s,rear,lead,.038,.017,.003)
        beam(d,rear+.009*ax,lead+.009*ax,.013,.004)
        for pin in (rear,lead):
            drum(s,pin,.038,.024,18,ax)
        cross = V((.165,0,.408))+.337*ax
        beam(s,lead+.028*ax,cross,.04,.014,.003)
        beam(d,lead+.035*ax,cross+.007*ax,.014,.004)
        drum(s,lead+.028*ax,.036,.02,18,ax)
        box(d,cross,(.072,.042,.078),.006)
        drum(b,cross+.022*ax,.021,.014,12,ax)
        for dh in (-.045,.045):
            axle(s,(.057,side*.328,.408+dh),(.384,side*.328,.408+dh),.008,8)
            axle(d,(.057,side*.328,.408+dh),(.057,side*.292,.408+dh),.008,8)
        box(d,(.057,side*.29,.408),(.021,.023,.115),.004)
        axle(s,cross,(.391,side*.337,.408),.014,12)
        # Polished cylinder chests and the high-pressure line.
        box(d,(.482,side*.335,.552),(.221,.121,.214),.009)
        drum(g,(.477,side*.36,.408),.077,.238,28,X,.007)
        for px in (.376,.58):
            drum(b,(px,side*.36,.408),.08,.013,28,X)
        drum(d,(.604,side*.36,.408),.069,.022,24,X,.005)
        drum(b,(.62,side*.36,.408),.031,.021,16,X,.005)
        cable(t,[(.52,side*.395,.453),(.52,side*.419,.482),(.52,side*.419,.543),
                 (.539,side*.419,.562),(.613,side*.419,.562),(.64,side*.406,.58),
                 (.64,side*.316,.636),(.64,side*.316,.661)],.009,10)
        drum(b,(.52,side*.419,.51),.014,.021,10)
        drum(b,(.599,side*.419,.562),.014,.021,10,X)
        box(g,(.476,side*.397,.559),(.186,.014,.127),.006)
        for i in range(4):
            x = .404+.025*i
            box(d,(x,side*.405,.56),(.014,.007,.074),.003)
        for x in (.394,.556):
            for h in (.511,.605):
                drum(s,(x,side*.406,h),.007,.007,6,Y)

    group('Boiler - lagging and brass cleats')
    z = .787
    drum(g,(-.011,0,z),.226,1.271,64,X,.009)
    drum(d,(.764,0,z),.23,.356,64,X,.006)
    group('Brass barrel bands')
    drum(b,(-.497,0,z),.233,.024,48,X,.004)
    instances[GROUP]=[X*(anchor+.497) for anchor in (-.228,.061,.343,.598,.88)]
    group('Handrails and feed pipes')
    for side in (-1,1):
        for x in (-.46,-.185,.088,.36,.647,.845):
            axle(b,(x,side*.204,.85),(x,side*.272,.85),.009,8)
        axle(b,(-.552,side*.266,.85),(.894,side*.266,.85),.009,10)
        cable(t,[(-.564,side*.188,.699),(-.337,side*.247,.699),
                 (.686,side*.247,.699),(.736,side*.246,.67),(.736,side*.216,.663)],.012,10)
        for x in (-.33,.347,.625):
            drum(b,(x,side*.247,.699),.019,.025,10,X)
        group('Footplate rivets '+str(side))
        instances[GROUP]=[X*(j*.093) for j in range(1,13)]
        drum(s,(-.399,side*.353,.669),.0057,.008,6,side*Y)
        group('Handrails and feed pipes')

    group('Smoke box - door, hinges and cast number')
    drum(d,(.951,0,z),.205,.05,48,X,.011)
    halo(b,(.97,0,z),.189,.009,48,X)
    for j in range(16):
        a = TAU*j/16
        drum(s,(.948,.216*cos(a),z+.216*sin(a)),.011,.018,6,X)
    for dh in (-.081,.081):
        box(s,(.979,.123,z+dh),(.017,.135,.022),.004)
        drum(d,(.972,.181,z+dh),.016,.052,12)
    for i in range(6):
        a = i*TAU/6+.4
        v = Y*cos(a)+Z*sin(a)
        c = V((.985,0,z))
        axle(d,c+.062*v,c+.175*v,.011,8)
        drum(b,c+.161*v,.014,.03,8,X)
    drum(b,(.989,0,z),.088,.049,36,X,.007)
    drum(r,(1.013,0,z),.075,.011,36,X)
    for y in (-.029,.029):
        for dz in (-.022,.022):
            halo(p,(1.02,y,z+dz),.022,.0055,16,X,5)

    group('Forward frame - pilot and drawhead')
    box(r,(1.016,0,.525),(.104,.801,.13),.009)
    box(d,(1.021,0,.589),(.134,.82,.025),.005)
    for side in (-1,1):
        box(r,(.985,side*.248,.463),(.089,.086,.153),.007)
        beam(d,(.773,side*.141,.417),(1.04,side*.231,.461),.051)
        beam(d,(1.085,side*.405,.192),(1.267,0,.192),.035,.031)
        for i in range(7):
            y = side*(.025+.056*i)
            beam(r,(1.26-.447*abs(y),y,.192),(1.05,y*.95,.473),.025,.026)
        drum(d,(1.098,side*.293,.531),.029,.091,12,X)
        drum(s,(1.151,side*.293,.531),.05,.025,24,X,.005)
        cable(d,[(.755,side*.241,.675),(.839,side*.257,.738),
                 (.931,side*.256,.741),(1.025,side*.301,.594)],.009,8)
        axle(b,(.755,side*.241,.67),(.755,side*.241,.749),.012,10)
        axle(d,(.753,side*.237,.736),(.759,side*.211,.776),.012,8)
        for j in range(3):
            drum(b,(1.073,side*(.086+.064*j),.53),.012,.015,8,X)
    box(d,(1.113,0,.498),(.12,.067,.079),.009)
    box(d,(1.178,0,.491),(.054,.104,.06),.008)

    group('Steam fittings - stack, sand and steam domes')
    turn(d,(.74,0,0),[(.107,.969),(.118,.999),(.113,1.021),(.068,1.037),
         (.07,1.112),(.126,1.24),(.127,1.276),(.099,1.32),(.074,1.32),
         (.071,1.298),(.062,1.155)],48)
    drum(b,(.74,0,1.027),.092,.018,32)
    halo(b,(.74,0,1.278),.127,.008,40)
    halo(b,(.74,0,1.315),.096,.007,40)
    for x,R,h in [(-.301,.115,1.181),(.164,.089,1.128)]:
        turn(g,(x,0,0),[(R*1.2,.966),(R*1.11,1.022),(R,1.039),
             (R,h-.047),(.98*R,h-.021),(.84*R,h-.007),(.53*R,h)],32)
        drum(b,(x,0,h-.044),R*1.054,.019,32,bevel=.004)
        drum(b,(x,0,1.033),R*1.095,.015,32)
        drum(b,(x,0,h+.007),R*.47,.02,24,bevel=.004)
    for side in (-1,1):
        cable(t,[(.164,side*.081,1.067),(.164,side*.175,1.022),
                 (.12,side*.224,.945),(.02,side*.237,.808),(-.045,side*.213,.606)],.006,8)
    for i in range(2):
        x = -.331+.058*i
        drum(d,(x,0,1.198),.019,.037,12)
        drum(b,(x,0,1.234),.023,.053,12)
    drum(b,(-.476,.1,1.099),.014,.253,12)
    drum(b,(-.476,.1,1.204),.029,.107,20,bevel=.005)
    cable(t,[(-.459,.1,1.163),(-.406,.1,1.163),(-.37,.088,1.092)],.008,8)

    group('Signals - hanging bell and oil lantern')
    for side in (-1,1):
        drum(b,(.421,side*.085,.998),.023,.022,12)
        drum(b,(.421,side*.087,1.087),.014,.038,10)
    cable(d,[(.421,-.085,.974),(.421,-.087,1.11)] +
             [(.421,.087*sin(i*pi/12),1.11+.062*cos(i*pi/12)) for i in range(-5,6)] +
             [(.421,.087,1.11),(.421,.085,.974)],.009,9)
    turn(b,(.421,0,0),[(.065,1.051),(.063,1.063),(.049,1.072),
         (.039,1.119),(.023,1.136),(.014,1.14),(.012,1.17)],28)
    drum(t,(.421,0,1.047),.017,.029,12)
    box(d,(.976,0,.973),(.164,.156,.054),.009)
    box(g,(.994,0,1.059),(.125,.151,.146),.012)
    drum(b,(1.054,0,1.061),.07,.041,32,X,.006)
    drum(p,(1.074,0,1.061),.054,.009,32,X)
    halo(b,(1.077,0,1.061),.06,.005,32,X)
    box(b,(.997,0,1.135),(.162,.175,.015),.004)
    turn(d,(.997,0,0),[(.073,1.14),(.035,1.167),(.027,1.183)],20)
    drum(b,(.997,0,1.188),.019,.025,12)
    for side in (-1,1):
        drum(b,(.995,side*.074,1.061),.044,.011,20,side*Y)
        drum(d,(.995,side*.081,1.061),.037,.008,20,side*Y)
        drum(r,(.995,side*.087,1.061),.027,.009,20,side*Y,bevel=.004)
    for j in range(4):
        a = TAU*(j+.5)/4
        q = V((1.08,0,1.061))+(cos(a)*Y+sin(a)*Z)*.055
        drum(d,q,.0048,.009,8,X)

    # A paneled cab with open glazing, an arched roof, steps and a backhead.
    group('Cab - coachwork and lining')
    box(w,(-.868,0,.688),(.674,.711,.068),.012)
    for side in (-1,1):
        y = .322*side
        box(g,(-.863,y,.802),(.626,.047,.179),.009)
        box(w,(-.858,.343*side,.799),(.529,.013,.127),.005)
        for x in (-1.151,-.852,-.574):
            box(w,(x,y,1.013),(.046,.052,.301),.005)
        box(w,(-.855,y,1.152),(.653,.062,.061),.007)
        for z0 in (.738,.864,.892,1.125):
            box(b,(-.862,.35*side,z0),(.587,.009,.01))
        for x in (-1.151,-.852,-.574):
            box(b,(x,.35*side,1.006),(.011,.008,.241))
        for x in (-1.123,-.6):
            box(b,(x,.35*side,.799),(.009,.009,.129))
        # Ends of the barrel roof and narrow board along its spring line.
        box(g,(-.866,.373*side,1.172),(.768,.028,.049),.005)
        box(b,(-.866,.389*side,1.166),(.766,.008,.015))
        # Burnished oval number plates with an inset black field and wing stripes.
        center = V((-.851,.354*side,.80))
        for color,rx,rz,dy in [(b,.101,.067,0),(d,.092,.058,.005)]:
            rim = [center+rx*cos(j*TAU/32)*X+rz*sin(j*TAU/32)*Z for j in range(32)]
            loft(color,[[pt+Y*(dy*side+off) for pt in rim] for off in (.005,-.005)])
        for xsign in (-1,1):
            for j in (-1,0,1):
                L=.113-.035*abs(j)
                box(b,center+V((xsign*(.1+L*.5),-side*.001,j*.015)),(L,.009,.006))
            for zsign in (-1,1):
                halo(p,center+V((xsign*.028,side*.012,zsign*.018)),.018,.0045,13,Y,5)
            drum(b,center+V((xsign*.072,side*.012,0)),.0065,.008,8,Y)
        # Corner spandrels and brass drip rails above the paired windows.
        for pane in (-1.001,-.713):
            for half in (-1,1):
                cable(b,[(pane+half*(.076+.068*sin(q*pi/14)),side*.349,
                          1.075+.049*cos(q*pi/14)) for q in range(8)],.005,6)
            box(w,(pane,side*.349,.889),(.272,.026,.021),.004)
        for x in (-1.17,-1.072):
            beam(d,(x,side*.299,.657),(x,side*.364,.286),.017)
            cable(b,[(x,side*.324,.856),(x,side*.386,.856),(x,side*.388,.707),
                     (x,side*.338,.692)],.009,8)
        for j in range(3):
            box(w,(-1.12,side*(.382-.021*j),.326+.111*j),(.169,.103,.024),.004)
        box(w,(-.977,side*.209,.762),(.159,.146,.107),.012)
    box(d,(-.645,0,.798),(.058,.526,.294),.009)
    box(w,(-.568,0,1.141),(.046,.646,.063),.005)
    for y in (-.134,0,.134):
        box(w,(-.562,y,1.043),(.045,.024,.251),.004)
    for side in (-1,1):
        box(w,(-1.155,side*.231,.81),(.056,.188,.188),.006)
        drum(b,(-.68,side*.125,.884),.051,.033,20,X)
        drum(p,(-.7,side*.125,.884),.043,.009,20,X)
        axle(d,(-.706,side*.125,.884),(-.706,side*.108,.908),.004,6)
        for j in range(-4,5):
            angle=j*.54
            v=cos(angle)*Z+sin(angle)*Y
            center=V((-.705,.125*side,.884))
            axle(d,center+v*.029,center+v*.037,.002,5)
        cable(t,[(-.686,side*.237,.703),(-.686,side*.237,.866),(-.596,side*.237,.901)],.009,8)
    drum(d,(-.69,0,.787),.08,.071,24,X)
    halo(b,(-.728,0,.787),.07,.007,24,X)
    for j in range(-2,3):
        box(d,(-.728,.019*j,.785),(.012,.008,.072))
    box(w,(-1.158,0,1.151),(.037,.693,.042),.006)
    for side in (-1,1):
        axle(b,(-1.16,side*.145,.878),(-1.16,side*.145,1.148),.011,10)
        axle(b,(-1.16,side*.134,.893),(-1.16,side*.33,.893),.012,10)
        box(b,(-1.183,side*.238,.819),(.008,.144,.009))
        axle(b,(-1.185,side*.168,.795),(-1.185,side*.168,.843),.007,8)
        axle(b,(-1.185,side*.308,.795),(-1.185,side*.308,.843),.007,8)
    # Backhead, dial bezels, brake lever and its fitted pawl.
    axle(s,(-.834,0,.716),(-.87,.081,.94),.009,10)
    oval(w,(-.87,.081,.945),(.018,.018,.03),12,7)
    drum(b,(-.811,-.118,.738),.038,.058,16,bevel=.004)
    drum(s,(-.811,-.118,.837),.011,.167,10)
    halo(r,(-.811,-.118,.924),.057,.008,28)
    for i in range(3):
        a = TAU*i/3
        axle(d,(-.811,-.118,.919),(-.811+.054*cos(a),-.118+.054*sin(a),.924),.0045,7)
    drum(b,(-.811,-.118,.927),.014,.02,8)
    group('Cab - rolled roof and ridge ventilator')
    for x in (-1.247,-.474):
        points=[]
        for j in range(17):
            y = -.408+.816*j/16
            points.append((x,y,1.242-.425*y*y))
        cable(b,points,.009,8)
    roof = []
    for x in (-1.247,-.474):
        line = []
        for j in range(17):
            y = -.408+.816*j/16
            line.append((x,y,1.25-.425*y*y))
        roof.append(line+[(x,y,z-.025) for x,y,z in reversed(line)])
    loft(d,[r0[::-1] for r0 in roof],smooth=False)
    group('Roof - raised seam')
    instances[GROUP]=[X*(j*.122) for j in range(1,7)]
    line=[]
    for i in range(13):
        y = -.402+.804*i/12
        line.append((-1.225,y,1.249-.425*y*y))
    cable(d,line,.005,6)
    group('Ridge ventilator')
    box(g,(-.861,0,1.274),(.352,.226,.067),.013)
    for side in (-1,1):
        for i in range(5):
            box(d,(-.978+i*.058,side*.113,1.278),(.04,.007,.028),.003)
    box(b,(-.861,0,1.311),(.384,.251,.014),.004)
    group('Feed lines - cylinder cocks and lubricators')
    for side in (-1,1):
        # Manifold on the footplate, cap screws and wheel arch beading.
        for j in range(8):
            q = TAU*j/8
            drum(s,(.618,side*.36+.053*cos(q),.408+.053*sin(q)),.007,.013,6,X)
        group('Wheel guard '+str(side))
        instances[GROUP]=[X*-.567]
        x = -.266
        line = [(x+.267*cos(q*pi/22),side*.276,.393+.266*sin(q*pi/22)) for q in range(23)]
        cable(d,line[4:19],.011,8)
        cable(b,[(xx,yy+side*.01,zz) for xx,yy,zz in line[4:19]],.004,6)
        for points in (line[4:8],line[15:19]):
            for k in (0,-1):
                xx,yy,zz = points[k]
                axle(d,(xx,yy,zz),(xx,side*.235,.661),.008,6)
        group('Feed lines - cylinder cocks and lubricators')
        drum(d,(.306,side*.296,.721),.034,.081,16,bevel=.004)
        drum(b,(.306,side*.296,.763),.035,.014,16,bevel=.003)
        cable(t,[(.306,side*.296,.748),(.371,side*.296,.748),
                 (.384,side*.31,.718),(.384,side*.329,.631)],.006,8)
        # Narrow brass bands at the foot of each cab riser.
        for x in (-1.17,-1.072):
            for z in (.748,.826):
                drum(b,(x,side*.387,z),.012,.018,8)
    # Pinstriped lining flanks each brass strap.
    group('Lagging - brass pinstripes')
    x=-.52
    instances[GROUP]=[X*(anchor+dx-x) for anchor in (-.497,-.228,.061,.343)
                      for dx in (-.023,.023) if abs(anchor+dx-x)>.00001]
    turn(b,(x,0,.787),[(.228,-.002),(.228,.002),(.225,.002),(.225,-.002)],
         48,X,True,[True,False,True,False])
    assemble()
    for name, offsets in instances.items():
        master = bpy.data.objects.get(name)
        for i,offset in enumerate(offsets):
            copy = bpy.data.objects.new(name+' '+str(i+2),master.data)
            copy.location=offset
            bpy.context.scene.collection.objects.link(copy)
