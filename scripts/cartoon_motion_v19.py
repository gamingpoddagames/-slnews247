"""Real Cartoon V19 — free original 2D adult anatomy + real-motion key poses.

2D cutout/ink artwork in a single SVG world coordinate space. True planted
feet with two-bone inverse kinematics, knee bends, shoulder counter-rotation,
pelvis compression, slow breathing, blinking, expressive eyes, jointed arms
and contact grips. No Blender, 3D, AI images or stock footage.
"""
from __future__ import annotations
from math import sin, cos, pi, hypot, atan2, sqrt
from html import escape

INK="#40332e"
def F(v): return f"{v:.2f}"
def clamp(v,a=0.,b=1.):return max(a,min(b,v))
def smooth(v): v=clamp(v);return v*v*(3-2*v)
def p(d,fill="none",stroke=INK,sw=2,extra=""):
    return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{F(sw)}" stroke-linejoin="round" stroke-linecap="round" {extra}/>'
def e(x,y,rx,ry,color,stroke="none",sw=1):
    return f'<ellipse cx="{F(x)}" cy="{F(y)}" rx="{F(rx)}" ry="{F(ry)}" fill="{color}" stroke="{stroke}" stroke-width="{F(sw)}"/>'

def knee_ik(hip,ankle,upper=70.,lower=70.,bend=1.):
    """Analytical two-link chain, knee forward and never through floor."""
    hx,hy=hip;ax,ay=ankle
    dx=ax-hx;dy=ay-hy
    distance=max(.001,hypot(dx,dy))
    dist=clamp(distance,abs(upper-lower)+.1,upper+lower-.01)
    # knee at circle-circle intersection, toward positive screen X
    a=(upper*upper-lower*lower+dist*dist)/(2*dist)
    hh=sqrt(max(0,upper*upper-a*a))
    ux=dx/distance;uy=dy/distance
    midx=hx+ux*a;midy=hy+uy*a
    kx=midx-uy*hh*bend
    ky=midy+ux*hh*bend
    return (kx,ky)

def gait(t, speed=1.45, phase=0):
    """Contact, recoil, passing and flight with stance-driven body response."""
    cycle=(t*speed+phase)%1.
    # True walk direction to screen-right: the planted foot tracks back
    # *relative to the walking pelvis* as that pelvis advances right.
    # This avoids treadmill/reverse-walking feet in V19.
    stride=26.0
    stance=.60
    if cycle<stance:
        foot_x=(stride/2)-stride*(cycle/stance)
        foot_y=0.0
    else:
        swing=(cycle-stance)/(1.0-stance)
        foot_x=(-stride/2)+stride*smooth(swing)
        foot_y=-18*sin(pi*swing)**1.5
    return foot_x,foot_y,cycle

def actor(x,y,scale=1.,kind="male",pose="walk",view="threequarter",t=0.,
          expression="neutral",shirt=None,skin=None,phase=0.,rail=None,
          speed=1.45,look=0.4,**unused):
    """Human feet at world (x,y); legs, head and hands physically connected."""
    female=str(kind).lower() in ("female","woman","lady")
    skin=skin or ("#ca9271" if female else "#bd8764")
    lit="#e2ad8a" if female else "#d4a07b"
    shad="#a97055" if female else "#95654b"
    shirt=shirt or ("#a44e66" if female else "#477aa3")
    shirtdark="#74354c" if female else "#345e80"
    shirtlight="#d48696" if female else "#83a7c3"
    pant="#e3d2ad" if female else "#b59c78"
    pantshadow="#bba786" if female else "#8a735a"
    hair="#2b2526" if female else "#2e2725"
    right=(view=="side")
    walking=pose=="walk"
    standing=pose in ("stand","talk","wave","hold_rail")
    seated=pose=="sit"
    # Body mass changes with support phase; seated figures keep stable pelvis.
    turn=0.8*sin(t*.8+phase*2) if walking else .3*sin(t*.7)
    speech=clamp(float(unused.get("speech",0)))
    emphasis=clamp(float(unused.get("emphasis",speech)))
    breath=1.1*sin(t*1.05+phase)+(2.0*emphasis if pose=="talk" else 0)
    stepA=gait(t,speed,phase)
    stepB=gait(t,speed,phase+.5)
    bounce=2.4*sin(t*speed*4*pi)**2 if walking else breath
    pelvis=-145+bounce
    shoulder=-248+bounce
    head_tilt=.9*sin(t*speed*2*pi+phase) if walking else 1.0*sin(t*.83)
    if pose=="talk":head_tilt+=2.2*sin(t*1.8)+1.5*emphasis
    sx=1 if right else 0
    # Consistent silhouette at every frame. Shadow goes beneath planted shoes.
    q=[f'<g id="v19-human-{escape(kind)}-{escape(pose)}" transform="translate({F(x)} {F(y)}) scale({F(scale)}) rotate({F(1.8*sin(t*1.25)+1.1*emphasis if pose=="talk" else 0)} 0 -145)">',
       e(0,3,57,8,"#26332f")]
    # Rear lower limb behind torso; front limb inked over it; keep feet on floor.
    def limb(sign,foot_info,far=False):
        hx=(sign*18 if not right else -3+sign*7)
        hip=(hx,pelvis+6)
        if seated:
            # Seat at hips -145; knees forward -85, feet grounded -5.
            ankle=((48 if sign==1 else 10),-8)
            knee=(62 if sign==1 else 32,-82)
        else:
            fx,fy,_=foot_info
            ankle=((hx+fx*.75) if not right else (hx+fx*.9+sign*5),-5+fy)
            knee=knee_ik(hip,ankle,70,70,bend=1)
        kx,ky=knee;ax,ay=ankle
        dark="#4c3e37"
        sw=23 if not far else 21
        out=[p(f"M{F(hip[0])} {F(hip[1])} Q{F((hip[0]+kx)/2)} {F((hip[1]+ky)/2)} {F(kx)} {F(ky)} L{F(ax)} {F(ay-8)}",
               "none",dark,sw+3),
             p(f"M{F(hip[0])} {F(hip[1])} Q{F((hip[0]+kx)/2)} {F((hip[1]+ky)/2)} {F(kx)} {F(ky)} L{F(ax)} {F(ay-8)}",
               "none",pant,sw),
             p(f"M{F(kx-6)} {F(ky+8)} Q{F(kx)} {F(ky+4)} {F(kx+7)} {F(ky+8)}",
               "none",pantshadow,2),
             p(f"M{F(ax-10)} {F(ay-4)} Q{F(ax+4)} {F(ay-12)} {F(ax+26)} {F(ay-6)} L{F(ax+24)} {F(ay+3)} H{F(ax-12)}Z",
               "#d6d5ca" if not female else "#936746",dark,2)]
        return ''.join(out)
    q.append(limb(-1,stepB,True))
    q.append(limb(1,stepA,False))
    # Torso with true shoulder/chest ribcage/waist contour and anatomy landmarks.
    q += [
      p(f"M-17 {F(shoulder)} Q-46 {F(shoulder-2)} -55 {F(shoulder+28)} "
        f"L-46 {F(pelvis+3)} Q-2 {F(pelvis+17)} 43 {F(pelvis+2)} "
        f"L54 {F(shoulder+29)} Q35 {F(shoulder-6)} 12 {F(shoulder)} Z",shirt,INK,2.5),
      p(f"M17 {F(shoulder+6)} Q43 {F(shoulder+36)} 36 {F(pelvis-14)} "
        f"L39 {F(pelvis)} 14 {F(pelvis+7)} Q24 {F(shoulder+46)} 17 {F(shoulder+6)}Z",
        shirtdark,"none"),
      p(f"M-44 {F(shoulder+43)} Q-33 {F(shoulder+55)} -32 {F(shoulder+80)}",
        "none",shirtlight,2.1),
      p(f"M39 {F(shoulder+42)} Q31 {F(shoulder+61)} 30 {F(shoulder+85)}",
        "none",shirtdark,2.2),
      p(f"M-37 {F(pelvis-5)} Q0 {F(pelvis+7)} 37 {F(pelvis-5)}","none",pantshadow,2),
      p(f"M-11 {F(shoulder)} L-12 {F(shoulder+12)} Q0 {F(shoulder+24)} 12 {F(shoulder+11)} "
        f"L13 {F(shoulder)}",skin,INK,1.6)
    ]
    if female:
        q += [p(f"M-20 {F(shoulder+10)} Q-6 {F(shoulder+30)} 13 {F(shoulder+9)}",
                stroke="#edcfbb",sw=3),
              p(f"M-13 {F(shoulder+39)} Q0 {F(shoulder+64)} -3 {F(pelvis-2)}",
                stroke=shirtlight,sw=1.5)]
    else:
        q.append(p(f"M-7 {F(shoulder+14)} L-7 {F(pelvis-6)}","none","#bdd0d6",2.2))
        q.append(p(f"M-12 {F(shoulder+8)} L0 {F(shoulder+20)} L12 {F(shoulder+8)}",
                   "none","#344f69",2.1))
    # Arms: elbows move opposite thighs in gait, rail pose has fixed world grip.
    def arm(sign,far=False):
        shoulder_x=(-42 if sign<0 else 44)
        shoulder_y=shoulder+27
        cycle=stepA[0] if sign<0 else stepB[0]
        elbow_x=shoulder_x+sign*12+(cycle*-.25 if walking else 0)
        elbow_y=shoulder_y+47
        wrist_x=elbow_x-sign*3+(cycle*-.4 if walking else 0)
        wrist_y=elbow_y+48
        if pose=="talk":
            beat=(.5+.5*sin(t*2.0+sign*1.55))
            lift=emphasis*(.35+.65*beat)
            a=.18+.65*lift
            bend=.65+1.85*lift
            elbow_x=shoulder_x+sign*47*sin(a)
            elbow_y=shoulder_y+47*cos(a)
            wrist_x=elbow_x+sign*48*sin(a+bend)
            wrist_y=elbow_y+48*cos(a+bend)
        elif pose=="wave" and sign==1:
            elbow_x+=15;elbow_y-=81;wrist_x+=7;wrist_y-=147
        elif pose=="hold_rail" and sign==1:
            # A target in local character coordinates: standing bus strap.
            target=(rail[0],rail[1]) if rail else (42,-358)
            wrist_x,wrist_y=target
            elbow_x=(shoulder_x+wrist_x)/2+22
            elbow_y=(shoulder_y+wrist_y)/2+5
        fore=[p(f"M{F(shoulder_x)} {F(shoulder_y)} L{F(elbow_x)} {F(elbow_y)} L{F(wrist_x)} {F(wrist_y)}",
                "none",INK,18),
              p(f"M{F(shoulder_x)} {F(shoulder_y)} L{F(elbow_x)} {F(elbow_y)} L{F(wrist_x)} {F(wrist_y)}",
                "none",skin,14),
              p(f"M{F(shoulder_x)} {F(shoulder_y)} L{F(elbow_x)} {F(elbow_y)}","none",INK,23),
              p(f"M{F(shoulder_x)} {F(shoulder_y)} L{F(elbow_x)} {F(elbow_y)}","none",shirt,20),
              p(f"M{F(elbow_x+sign*3)} {F(elbow_y-2)} L{F(wrist_x+sign*2)} {F(wrist_y-3)}",
                stroke=shad,sw=1.2,extra='opacity=".45"')]
        fore.append(e(wrist_x,wrist_y,8,10,skin,INK,1.4))
        # Three visible joined knuckles; restrained animation-friendly fingers.
        for k in (-4,0,4):
            fore.append(p(f"M{F(wrist_x+k)} {F(wrist_y+4)} l1 7",stroke=shad,sw=1.0))
        if pose=="hold_rail" and sign==1:
            fore.append(p(f"M{F(wrist_x-7)} {F(wrist_y)} q-5 7 1 14",
                          stroke=INK,sw=1.8))
        return ''.join(fore)
    q.append(arm(-1,True))
    q.append(arm(1))
    # Neck and head share one local anatomical system, no floating face.
    # Nose/front direction varies between 3/4 and profile rendering.
    head=[]
    base_top=-356+bounce
    face_offset=1.2*sin(t*.83)
    if right:
        # Profile skull, real projecting nose/ear, one visible near eye.
        head += [
          p(f"M-26 {F(base_top+38)} Q-37 {F(base_top+8)} -10 {F(base_top-4)} "
            f"Q20 {F(base_top-7)} 30 {F(base_top+21)} L34 {F(base_top+39)} "
            f"L44 {F(base_top+47)} L37 {F(base_top+52)} Q35 {F(base_top+73)} "
            f"12 {F(base_top+78)} Q-20 {F(base_top+68)} -26 {F(base_top+38)}Z",
            skin,INK,2.6),
          p(f"M13 {F(base_top+30)} Q28 {F(base_top+51)} 14 {F(base_top+70)} "
            f"L12 {F(base_top+78)} Q34 {F(base_top+68)} 37 {F(base_top+52)}Z",
            shad,"none"),
          p(f"M-30 {F(base_top+40)} Q-34 {F(base_top+11)} -11 {F(base_top-4)} "
            f"Q16 {F(base_top-9)} 33 {F(base_top+18)} Q22 {F(base_top+13)} "
            f"16 {F(base_top+9)} Q3 {F(base_top+23)} -14 {F(base_top+21)}Z",
            hair,INK,2),
          e(-20,base_top+39,8,11,skin,INK,1.5),
          p(f"M16 {F(base_top+29)} Q25 {F(base_top+26)} 31 {F(base_top+32)}",
            stroke=INK,sw=2.1),
          e(26,base_top+41,4.7,3.6,"#f4ece1",INK,1.1),
          e(27,base_top+41,2.2,2.3,"#302e2b"),
          p(f"M33 {F(base_top+50)} l7 5 l-7 3",stroke=shad,sw=1.5)]
    else:
        head += [
          p(f"M-30 {F(base_top+38)} Q-32 {F(base_top+5)} -3 {F(base_top-6)} "
            f"Q24 {F(base_top-7)} 32 {F(base_top+23)} Q38 {F(base_top+55)} "
            f"15 {F(base_top+75)} Q0 {F(base_top+86)} -17 {F(base_top+73)} "
            f"Q-33 {F(base_top+60)} -30 {F(base_top+38)}Z",skin,INK,2.5),
          p(f"M20 {F(base_top+27)} Q37 {F(base_top+50)} 15 {F(base_top+74)}Z",shad,"none"),
          p(f"M-30 {F(base_top+36)} Q-38 {F(base_top+8)} -16 {F(base_top-6)} "
            f"Q10 {F(base_top-17)} 27 {F(base_top+1)} Q39 {F(base_top+10)} "
            f"32 {F(base_top+35)} Q23 {F(base_top+19)} 15 {F(base_top+13)} "
            f"Q-8 {F(base_top+25)} -27 {F(base_top+41)}Z",hair,INK,2),
          e(-31,base_top+43,8.1,10.5,skin,INK,1.5)
        ]
        for ex,ey in ((-15,base_top+44),(14,base_top+42)):
            if sin(t*1.31+phase*3)>.995:
                head.append(p(f"M{F(ex-5)} {F(ey)} Q{F(ex)} {F(ey+2)} {F(ex+6)} {F(ey)}",
                              stroke=INK,sw=2))
            else:
                head += [
                   p(f"M{F(ex-6)} {F(ey)} Q{F(ex)} {F(ey-6)} {F(ex+6)} {F(ey)}Z",
                     "#f7ecdf",INK,1.1),
                   e(ex+(look-.5)*3,ey-1,2.7,3.0,"#272d2e"),
                   e(ex+(look-.5)*3-1,ey-2,1,1,"#fff8ea")]
        head.append(p(f"M-21 {F(base_top+34)} q8 -5 14 1 M8 {F(base_top+33)} q8 -5 15 0",
                      stroke=INK,sw=2.3))
        head.append(p(f"M1 {F(base_top+41)} Q-3 {F(base_top+56)} "
                      f"7 {F(base_top+58)}",stroke=shad,sw=1.6))
    if female:
        head.append(p(f"M-21 {F(base_top+12)} Q-48 {F(base_top+7)} "
                      f"-47 {F(base_top+34)} Q-46 {F(base_top+44)} "
                      f"-29 {F(base_top+46)}Z",hair,INK,1.6))
        head.append(e(-32,base_top+48,2.8,3.5,"#bf9665"))
    mouth=4 if pose=="talk" else 0
    if pose=="talk":mouth=9*speech**.7
    if right:
        head.append(e(33,base_top+65,3.6,1+mouth,"#753d3c",INK,1.2))
    elif pose=="talk" and speech>.045:
        w=6+4*speech
        cy=base_top+66
        head.append(p(f"M{F(2-w)} {F(cy)} Q2 {F(cy-2)} {F(2+w)} {F(cy)} Q2 {F(cy+mouth*2)} {F(2-w)} {F(cy)}Z","#54292d","#874f47",1.4))
        if mouth>2:
            head.append(p(f"M{F(2-w*.7)} {F(cy+.5)} Q2 {F(cy+2)} {F(2+w*.7)} {F(cy+.5)} L{F(2+w*.55)} {F(cy+2.5)} Q2 {F(cy+4)} {F(2-w*.55)} {F(cy+2.5)}Z","#f7e9db","none"))
    else:
        head.append(p(f"M-7 {F(base_top+68)} Q3 {F(base_top+71)} 12 {F(base_top+68)}",
                      stroke="#874f47",sw=1.8))
    # Hair/facial features rotate a small amount around the *real* neck.
    q.append(f'<g transform="translate(0 28) rotate({F(head_tilt)} 0 {F(base_top+75)})">{"".join(head)}</g>')
    q.append('</g>')
    return ''.join(q)

def test_frame(t=.4):
    return actor(300,610,1.,"female","walk",t=t)

# Adapted from Real-Cartoon-Cloud drawing_studio/motion_v19.py at a234507a0b20f9df9ff6a05dc685a2a1a407fa3d.
