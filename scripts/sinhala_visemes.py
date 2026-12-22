"""Sinhala text-guided visemes with measured phrase durations.
Approximate within-phrase alignment, not a phoneme forced aligner.
"""
import unicodedata

SHAPES={
    "REST":(0.,1.), "MBP":(0.,.98), "A":(.78,1.02),
    "AA":(.96,1.04), "I":(.30,1.09), "U":(.38,.86),
    "E":(.48,1.06), "O":(.62,.88), "FV":(.16,.98),
    "TD":(.32,1.), "KG":(.48,1.), "SH":(.34,.94),
    "R":(.38,1.), "N":(.28,1.)
}
VOWELS={}
for chars,shape in [("අැඇ","A"),("ආාෑඈ","AA"),("ඉඊිී","I"),("උඌුූ","U"),("එඒඓෙේෛ","E"),("ඔඕඖොෝෞ","O"),("ඍෘෲ","R")]:
    VOWELS.update(dict.fromkeys(chars,shape))
CONSONANTS={}
for chars,shape in [("මපබභඹ","MBP"),("ෆ","FV"),("තථදධටඨඩඪළල","TD"),("කඛගඝඟහ","KG"),("සශෂචඡජඣ","SH"),("රයව","R"),("නණඤඥඞං","N")]:
    CONSONANTS.update(dict.fromkeys(chars,shape))

def units(text):
    result=[]
    text=unicodedata.normalize("NFC",text)
    i=0
    while i<len(text):
        c=text[i]; i+=1
        if c in CONSONANTS:
            result.append((CONSONANTS[c],.55))
            if i<len(text) and text[i]=="්":
                i+=1
            elif i<len(text) and text[i] in VOWELS and unicodedata.category(text[i]).startswith("M"):
                v=text[i];i+=1
                result.append((VOWELS[v],1.45 if v in "ාෑීූේෝෲ" else 1.))
            else:
                result.append(("A",.85))
        elif c in VOWELS:
            result.append((VOWELS[c],1.35 if c in "ආඈඊඌඒඕ" else 1.))
        elif c.isspace() or c in ",.!?;:।":
            result.append(("REST",.35 if c.isspace() else .8))
        elif c.isalnum():
            result.append(("A",.7))
    return result or [("REST",1.)]

def timeline(phrases,levels,fps):
    result=[SHAPES["REST"]]*len(levels)
    for phrase in phrases:
        tokens=units(phrase["text"])
        total=sum(w for _,w in tokens)
        start=phrase["start"]; end=phrase["end"]
        cursor=start
        for name,w in tokens:
            stop=cursor+(end-start)*w/total
            for i in range(max(0,round(cursor*fps)),min(len(result),round(stop*fps))):
                opening,width=SHAPES[name]
                amp=max(0.,min(1.,float(levels[i])))
                result[i]=(opening*(.72+.28*amp) if amp>.065 else 0.,width if amp>.065 else 1.)
            cursor=stop
    # Blend adjacent mouth poses to avoid abrupt lip-width changes.
    # Keep measured silence and bilabial closures fully closed.
    blended=[]
    for i,(a,w) in enumerate(result):
        if a==0 or levels[i]<=.065:
            blended.append((0.,1. if levels[i]<=.065 else w))
            continue
        prev=result[max(0,i-1)]
        nxt=result[min(len(result)-1,i+1)]
        opening=.20*prev[0]+.60*a+.20*nxt[0]
        width=.20*prev[1]+.60*w+.20*nxt[1]
        # Quiet consonants retain their shape; stronger syllables open the jaw.
        energy=max(0.,min(1.,float(levels[i])))
        opening*=.65+.35*energy
        blended.append((min(1.,opening),width))
    return blended
