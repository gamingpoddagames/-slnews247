"""Original CPU-only broadcast presenter, articulated SVG; no external assets."""
from math import sin, cos, pi
from xml.sax.saxutils import escape

def clamp(x): return max(0.,min(1.,float(x)))
def presenter(t, speech, emphasis):
    s=clamp(speech); g=clamp(emphasis)
    sway=.45*sin(t*1.3); nod=1.2*sin(t*1.8)+2.1*g
    blink=abs((t+.3)%4.7-2.35)<.09 or abs((t+.8)%7.1-3.5)<.07
    gaze=1.7*sin(t*.9)+.7*sin(t*2.3)
    brow=2.5*g
    eyes=1 if blink else 7
    mouth=1+11*s**.7
    def arm(side):
        # Seated presenter: elbows and forearms rest on the desktop.
        x=325+side*91; y=253
        ex=325+side*126; ey=389
        wx=325+side*48; wy=422
        d=f'M{x} {y} Q{ex} 315 {ex} {ey} Q{ex} 411 {wx} {wy}'
        return f'<path d="{d}" stroke="#0b1c31" stroke-width="47" fill="none" stroke-linecap="round" stroke-linejoin="round"/><path d="{d}" stroke="url(#suit)" stroke-width="42" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
    def resting_hand(side):
        x=325+side*45
        return f'<g transform="translate({x} 421) scale({-side} 1)"><path d="M-22 -11 L-4 -11 L-4 12 L-22 12Z" fill="#edf2f7"/><path d="M-6 -9 Q4 -13 12 -7 L26 0 Q30 3 26 7 L18 5 L28 10 Q30 14 25 15 L15 11 Q20 17 15 18 L5 12 Q8 17 3 17 L-8 10Z" fill="url(#skin)" stroke="#925c48" stroke-width="1.2"/><path d="M7 1 L18 5 M5 6 L15 11" stroke="#a86e54" fill="none" stroke-width="1.1"/></g>'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="650" height="485" viewBox="0 0 650 485">
<defs><linearGradient id="suit" x2="1" y2="1"><stop stop-color="#395875"/><stop offset="1" stop-color="#10243e"/></linearGradient><linearGradient id="skin" x2=".8" y2="1"><stop stop-color="#efb990"/><stop offset=".55" stop-color="#cb8b66"/><stop offset="1" stop-color="#a96950"/></linearGradient><linearGradient id="hair" x2=".7" y2="1"><stop stop-color="#433932"/><stop offset="1" stop-color="#151820"/></linearGradient></defs>
<g opacity=".18" fill="none" stroke="#7fc5ff"><circle cx="325" cy="210" r="195"/><circle cx="325" cy="210" r="170"/><path d="M30 90H620 M30 160H620 M30 230H620 M30 300H620 M30 370H620"/></g>
<g transform="rotate({sway:.2f} 325 420)">
<path d="M235 225 Q260 209 292 205 L358 205 Q390 209 415 225 L440 445 H210Z" fill="url(#suit)" stroke="#0b1c31" stroke-width="2"/>
<path d="M291 207 L325 239 L359 207 L346 353 H304Z" fill="#f2f5fa"/>
<path d="M318 241 L332 241 L338 252 L325 266 L312 252Z M325 263 L338 326 L325 350 L312 326Z" fill="#b32d45"/>
<path d="M289 211 L264 232 L280 270 L269 285 L304 353Z M361 211 L386 232 L370 270 L381 285 L346 353Z" fill="#25425f" stroke="#55718b" stroke-width="1.3"/>
<path d="M375 293 h28 l-3 7 h-25Z" fill="#e4ebf4"/><circle cx="325" cy="375" r="4" fill="#7d92a8"/>
{arm(-1)}{arm(1)}
<g transform="rotate({nod:.2f} 325 206)">
<path d="M300 171 H350 V215 Q325 236 300 215Z" fill="url(#skin)" stroke="#a36b52"/>
<ellipse cx="274" cy="129" rx="12" ry="19" fill="#c88b68"/><ellipse cx="376" cy="129" rx="12" ry="19" fill="#c88b68"/>
<path d="M276 94 Q276 47 325 44 Q374 47 374 94 L370 150 Q365 179 344 192 Q325 204 306 192 Q285 179 280 150Z" fill="url(#skin)" stroke="#a36b52" stroke-width="1.5"/>
<path d="M276 111 Q261 64 290 45 Q315 22 347 39 Q384 43 379 86 L373 111 L364 80 Q341 87 321 64 Q303 87 287 82Z" fill="url(#hair)"/>
<path d="M286 65 Q310 34 343 47 M298 56 Q322 38 355 55" fill="none" stroke="#65574d" stroke-width="2" opacity=".55"/>
<path d="M288 109 Q301 {102-brow:.1f} 314 109 M336 109 Q349 {102-brow:.1f} 362 109" stroke="#42312b" stroke-width="4" stroke-linecap="round" fill="none"/>
<ellipse cx="301" cy="122" rx="12" ry="{eyes}" fill="#f9eee5" stroke="#8b5a49"/><ellipse cx="349" cy="122" rx="12" ry="{eyes}" fill="#f9eee5" stroke="#8b5a49"/>
{'' if blink else f'<circle cx="{301+gaze:.1f}" cy="122" r="5" fill="#392b29"/><circle cx="{349+gaze:.1f}" cy="122" r="5" fill="#392b29"/><circle cx="{299+gaze:.1f}" cy="120" r="1.5" fill="white"/><circle cx="{347+gaze:.1f}" cy="120" r="1.5" fill="white"/>'}
<path d="M325 124 L319 145 Q325 150 333 145" stroke="#a56b50" stroke-width="2" fill="none"/>
<path d="M291 154 Q298 182 325 193 Q352 182 359 154 Q349 172 325 176 Q301 172 291 154Z" fill="#49352e" opacity=".36"/>
<ellipse cx="325" cy="163" rx="{10+5*s:.2f}" ry="{mouth:.2f}" fill="#542b30" stroke="#99584e" stroke-width="1.4"/>
{f'<path d="M{315-3*s:.1f} 160 Q325 157 {335+3*s:.1f} 160 L335 163 H315Z" fill="#fff0e5"/>' if s>.25 else ''}
</g></g>
<path d="M0 408 Q325 396 650 408 L650 446 H0Z" fill="#345776"/><path d="M0 446 H650 V485 H0Z" fill="#112c4c"/><path d="M0 446 H650" stroke="#6d9cc7" stroke-width="3"/>{resting_hand(-1)}{resting_hand(1)}
</svg>'''
