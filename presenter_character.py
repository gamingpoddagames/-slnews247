# Adapted from Real-Cartoon-Cloud/comedy_studio/v2/characters.py (person rig).
"""Expressive original 2D people, natural proportions, procedural poses and mouth shapes."""
import math


SKINS = {"woman":"#b9825d","man":"#a87555","driver":"#86583d"}


def person(x, ground, scale, kind="woman", talk=0, wave=0, seed=0):
    skin=SKINS.get(kind,SKINS["man"])
    hair="#262723" if kind!="driver" else "#4a3b31"
    outline="#493d35"
    female=kind=="woman"
    shirt="#243e62" if female else "#243e62"
    trouser="#514f61" if not female else "#436c69"
    sway=math.sin(wave*2.1+seed)*3.3
    blink=abs(math.sin(wave*1.0+seed))>.986
    eye_h=1.0 if blink else 4.3
    mouth=0.9+talk*10
    head_tilt=2.2*math.sin(wave*.74+seed)+1.8*talk
    breath=1.2*math.sin(wave*1.35+seed)
    s=[f'<g transform="translate({x:.1f},{ground:.1f}) scale({scale:.3f})">']
    # Ground contact shadow and shaded shoes.
    s += ['<ellipse cx="0" cy="4" rx="65" ry="13" fill="#292c2c" opacity=".16"/>']
    for z,lean in [(-23,-9-sway),(22,7+sway)]:
        s += [f'<path d="M{z-10} -71 Q{z-10+lean*.3:.1f} -45 {z+lean:.1f} -2 L{z+lean+16:.1f} 1 L{z+15} -78Z" fill="{trouser}" stroke="{outline}" stroke-width="3"/>',
              f'<path d="M{z+lean-10:.1f} -5 L{z+lean+30:.1f} -4 Q{z+lean+36:.1f} 5 {z+lean+22:.1f} 9 H{z+lean-12:.1f}Z" fill="#333739"/>']
    # Grounded feet remain independent of subtle torso breathing.
    s.append(f'<g transform="translate({sway*.25:.1f} {breath:.1f})">')
    # torso and natural cloth folds
    if female:
        s += ['<path d="M-39 -185 Q0 -207 39 -185 Q48 -151 46 -101 L57 -64 Q0 -43 -57 -64 L-46 -110Z" fill="#243e62" stroke="#334c4c" stroke-width="3"/>',
              '<path d="M-34 -180 Q21 -146 21 -100 L49 -70 Q25 -60 -2 -65 Q10 -127 -34 -180Z" fill="#57728e" opacity=".53"/>',
              '<path d="M-38 -179 Q-6 -144 8 -119" fill="none" stroke="#d9e4ef" stroke-width="8" opacity=".75"/>',
              '<path d="M-43 -106 Q0 -96 44 -110" fill="none" stroke="#315153" stroke-width="3"/>']
    else:
        s += [f'<path d="M-47 -185 Q0 -206 47 -185 L47 -80 Q0 -68 -45 -80Z" fill="{shirt}" stroke="{outline}" stroke-width="3"/>',
              '<path d="M-7 -195 L-7 -91" stroke="#e7edf5" stroke-width="3" opacity=".65"/>',
              '<path d="M-38 -176 Q-29 -121 -36 -97" fill="none" stroke="#f1cca2" stroke-width="4" opacity=".4"/>',
              '<path d="M-13 -189 L0 -178 L12 -190" fill="#ffffff" stroke="#7a604f" stroke-width="2"/>']
        for y in (-166,-137,-109):
            s.append(f'<circle cx="-7" cy="{y}" r="2.5" fill="#76594b"/>')
    # Neck behind face
    s.append(f'<path d="M-16 -200 L-15 -170 Q0 -161 16 -172 L15 -201Z" fill="{skin}" stroke="{outline}" stroke-width="2"/>')
    # Legs/arms: separate segments show bent elbow. High-quality pose variation.
    for sign in (-1,1):
        sx=sign*43
        elbow=sign*(59+wave*0.7)+sway*.2
        wrist=sign*(45+9*math.sin(wave+seed)+12*talk)+(13 if sign==1 else 0)
        hand_y=-83+(12*math.sin(wave*2+seed) if sign==1 else 0)-22*talk
        s.append(f'<path d="M{sx} -175 Q{sx+sign*6:.1f} -147 {elbow:.1f} -124 L{wrist:.1f} {hand_y:.1f}" fill="none" stroke="{outline}" stroke-width="21" stroke-linecap="round" stroke-linejoin="round"/>')
        s.append(f'<path d="M{sx} -175 Q{sx+sign*6:.1f} -147 {elbow:.1f} -124 L{wrist:.1f} {hand_y:.1f}" fill="none" stroke="{skin}" stroke-width="16" stroke-linecap="round" stroke-linejoin="round"/>')
        s.append(f'<path d="M{sx} -176 L{sx+sign*8} -150" stroke="{shirt}" stroke-width="24" stroke-linecap="round"/>')
        s.append(f'<ellipse cx="{wrist:.1f}" cy="{hand_y:.1f}" rx="10" ry="14" fill="{skin}" stroke="{outline}" stroke-width="2"/>')
        for finger in range(3):
            fx=wrist+sign*(finger-1)*4
            s.append(f'<path d="M{fx:.1f} {hand_y+7:.1f} q{sign*2} 9 {sign*2} 12" stroke="{skin}" stroke-width="3" fill="none"/>')
    # Small independent head tilt around the neck joint.
    s.append(f'<g transform="rotate({head_tilt:.2f} 0 -213)">')
    # Ears, full face oval, shadows and cheek shading.
    s += [f'<ellipse cx="-33" cy="-217" rx="9" ry="13" fill="{skin}" stroke="{outline}" stroke-width="2"/>',
          f'<ellipse cx="33" cy="-217" rx="9" ry="13" fill="{skin}" stroke="{outline}" stroke-width="2"/>',
          f'<path d="M-33 -236 Q-26 -266 0 -268 Q29 -269 34 -237 Q40 -195 10 -182 Q0 -178 -14 -185 Q-42 -198 -33 -236Z" fill="{skin}" stroke="{outline}" stroke-width="2.7"/>',
          '<path d="M-26 -231 Q-24 -242 -18 -248" stroke="#ddb091" stroke-width="4" fill="none" opacity=".52"/>',
          '<path d="M-28 -215 Q-20 -208 -14 -215 M15 -214 Q23 -208 29 -216" stroke="#c08b6d" stroke-width="3" opacity=".48" fill="none"/>',
          f'<path d="M-35 -238 Q-39 -273 -13 -278 Q3 -293 24 -278 Q42 -271 37 -238 Q31 -252 27 -256 Q0 -254 -10 -263 Q-18 -251 -35 -238Z" fill="{hair}" stroke="{outline}" stroke-width="2"/>']
    if female:
        s.append(f'<path d="M32 -246 Q56 -217 34 -180 Q29 -181 24 -189 Q43 -223 32 -246Z" fill="{hair}"/>')
        s.append('<circle cx="-34" cy="-210" r="4" fill="#d1b078"/><circle cx="34" cy="-210" r="4" fill="#d1b078"/>')
    else:
        s.append(f'<path d="M-28 -244 Q0 -256 29 -242" fill="none" stroke="{hair}" stroke-width="7"/>')
    s += [
        '<path d="M-28 -199 Q-20 -196 -14 -199" fill="none" stroke="#e6ac88" stroke-width="3" opacity=".55"/>',
        '<path d="M15 -199 Q23 -195 29 -200" fill="none" stroke="#e6ac88" stroke-width="3" opacity=".55"/>'
    ]
    for eye_x in (-15,15):
        s.append(f'<path d="M{eye_x-9} -229 Q{eye_x} -234 {eye_x+7} -229" fill="none" stroke="{hair}" stroke-width="3"/>')
        s.append(f'<ellipse cx="{eye_x}" cy="-220" rx="4.2" ry="{eye_h:.1f}" fill="#292924"/>')
        if not blink:
            s.append(f'<circle cx="{eye_x-1}" cy="-222" r="1.4" fill="#fff4d7"/>')
    s += ['<path d="M-2 -214 Q-7 -199 -1 -197" fill="none" stroke="#855842" stroke-width="2"/>',
          f'<ellipse cx="0" cy="-191" rx="{7+talk*1.5:.1f}" ry="{mouth:.1f}" fill="#683e37" stroke="#6c473d" stroke-width="2"/>']
    if talk<.2: s.append('<path d="M-6 -191 Q0 -187 6 -191" fill="none" stroke="#e9b4a0" stroke-width="2"/>')
    else: s.append('<path d="M-5 -187 H5" stroke="#f7d5bb" stroke-width="2"/>')
    s.append('</g></g></g>')  # head, breathing torso, positioned rig
    return '\n'.join(s)


