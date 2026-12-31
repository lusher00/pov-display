import cadquery as cq
from cadquery import Assembly, Color
OUT='models/'
BLACK=Color(0.12,0.12,0.12); YEL=Color(0.95,0.75,0.1); GOLD=Color(0.85,0.7,0.3); TIN=Color(0.8,0.8,0.82)
GRN=Color(0.1,0.35,0.15); CER=Color(0.9,0.88,0.8); SIL=Color(0.75,0.75,0.75)
def box(x0,x1,y0,y1,z0,z1): return cq.Workplane('XY').box(x1-x0,y1-y0,z1-z0,centered=False).translate((x0,y0,z0))
def cyl(x,y,r,z0,z1): return cq.Workplane('XY').circle(r).extrude(z1-z0).translate((x,y,z0))
def save(a,name):
    a.save(OUT+name+'.step'); 
    bb=a.toCompound().BoundingBox(); print(name,[round(v,2) for v in (bb.xmin,bb.xmax,bb.ymin,bb.ymax,bb.zmin,bb.zmax)])

# XT30UPB-M: pins at (0,0) and (5,0). housing 10.2 x 5.2 x 10.0, tails 3.0 below
a=Assembly()
h=box(-2.6,7.6,-2.6,2.6,0,10.0).cut(box(-2.0,7.0,-2.0,2.0,3.0,10.0)).edges('|Z').chamfer(0.4)
a.add(h,color=YEL,name='housing')
p=cyl(0,0,1.0,3.0,9.0).union(cyl(5,0,1.0,3.0,9.0)).union(cyl(0,0,0.8,-3.0,3.0)).union(cyl(5,0,0.8,-3.0,3.0))
a.add(p,color=GOLD,name='pins'); save(a,'AMASS_XT30UPB-M')

# Micro-Fit 43045-1618: 2x8 vertical SMT, pitch 3.0, rows y=+-1.5 (contacts), leads to pads at y=+-4.7, tabs x=+-14.385. height 10.16
a=Assembly()
L=27.65; D=9.6; H=10.16
h=box(-L/2,L/2,-D/2,D/2,0.3,H)
for i in range(8):
    for r in (-1.5,1.5):
        h=h.cut(box(-10.5+3*i-1.2,-10.5+3*i+1.2,r-1.2,r+1.2,2.5,H))
h=h.union(box(-2.0,2.0,D/2,D/2+1.1,H-4.5,H-1.0))   # latch ramp
a.add(h,color=BLACK,name='housing')
m=None
for i in range(8):
    for r,s in ((-1.5,-1),(1.5,1)):
        x=-10.5+3*i
        q=box(x-0.32,x+0.32,r-0.32,r+0.32,0.3,8.6).union(box(x-0.4,x+0.4,min(s*D/2,s*5.97),max(s*D/2,s*5.97),0,0.3))
        m=q if m is None else m.union(q)
for s in (-1,1):
    m=m.union(box(min(s*L/2,s*15.2),max(s*L/2,s*15.2),-1.7,1.7,0,0.4))
a.add(m,color=TIN,name='contacts'); save(a,'Molex_Micro-Fit_43045-1618')

# Littelfuse Nano2 451/453: 6.1 x 2.69 x 2.69
a=Assembly()
a.add(box(-2.0,2.0,-1.3,1.3,0.05,2.65),color=CER,name='body')
a.add(box(-3.05,-1.9,-1.345,1.345,0,2.69).union(box(1.9,3.05,-1.345,1.345,0,2.69)),color=SIL,name='caps'); save(a,'Fuse_Littelfuse_NANO2')

# Keystone 5015 SMT test point: base 3.2 x 1.6, loop 1.5 high
a=Assembly()
t=box(-1.6,1.6,-0.8,0.8,0,0.2).union(box(-0.95,-0.75,-0.8,0.8,0,1.5)).union(box(0.75,0.95,-0.8,0.8,0,1.5)).union(box(-0.95,0.95,-0.8,0.8,1.3,1.5))
a.add(t,color=SIL,name='tp'); save(a,'TestPoint_Keystone_5015')

# Keystone 5011 THT multipurpose: bead at hole, loop 2.5 wide, top 4.6 above board, tail 3 below
a=Assembly()
a.add(cyl(0,0,1.2,0,1.4),color=BLACK,name='bead')
w=cyl(0,0,0.5,-3.0,1.4).union(box(-1.25,-0.95,-0.4,0.4,1.4,4.6)).union(box(0.95,1.25,-0.4,0.4,1.4,4.6)).union(box(-1.25,1.25,-0.4,0.4,4.3,4.6))
a.add(w,color=SIL,name='loop'); save(a,'TestPoint_Keystone_5011')

# Waveshare ESP32-S3-Zero on 2.54 pin headers. footprint: rows x=+-7.62, y -10.16..10.16 (fp y down -> model y up), USB end at fp y=-11.75 -> model y=+11.75
a=Assembly()
zb=2.54; t=1.0
a.add(box(-9,9,-11.75,11.75,zb,zb+t),color=Color(0.08,0.08,0.1),name='pcb')
hd=box(-8.89,-6.35,-11.43,11.43,0,zb).union(box(6.35,8.89,-11.43,11.43,0,zb)); a.add(hd,color=BLACK,name='header_plastic')
pn=None
for i in range(9):
    for x in (-7.62,7.62):
        q=box(x-0.32,x+0.32,-10.16+2.54*i-0.32,-10.16+2.54*i+0.32,-3.0,zb+t+0.6)
        pn=q if pn is None else pn.union(q)
a.add(pn,color=GOLD,name='pins')
a.add(box(-4.47,4.47,11.75-6.8,11.75+0.5,zb+t,zb+t+3.2).edges('|Y').fillet(1.0),color=SIL,name='usb_c')
a.add(box(-3.5,3.5,-3.5,3.5,zb+t,zb+t+0.85),color=BLACK,name='esp32_s3')
a.add(box(-1.0,1.0,-11.2,-8.0,zb+t,zb+t+1.2),color=CER,name='antenna')
a.add(box(-7.0,-4.5,3.0,5.5,zb+t,zb+t+1.5).union(box(4.5,7.0,3.0,5.5,zb+t,zb+t+1.5)),color=SIL,name='buttons')
save(a,'Waveshare_ESP32-S3-Zero')
