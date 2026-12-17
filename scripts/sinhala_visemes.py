"""Sinhala text-guided visemes with measured phrase durations.
Approximate within-phrase alignment, not a phoneme forced aligner.
"""
import unicodedata

SHAPES={
    "REST":(0.,1.), "MBP":(0.,.98), "A":(.86,1.03),
    "AA":(1.,1.05), "I":(.40,1.14), "U":(.48,.78),
    "E":(.62,1.11), "O":(.78,.82), "FV":(.20,.98),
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
                result[i]=(opening*(.85+.15*amp) if amp>.045 else 0.,width if amp>.045 else 1.)
            cursor=stop
    # Gentle transitions, preserving complete closure on MBP and silence.
    return [(0.,w) if a==0 else ((a*6+result[max(0,i-1)][0]+result[min(len(result)-1,i+1)][0])/8,w) for i,(a,w) in enumerate(result)]
