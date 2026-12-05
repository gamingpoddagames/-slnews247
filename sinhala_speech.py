"""Deterministic Sinhala spoken-number normalization. Never changes the displayed facts."""
import re
import unicodedata
from datetime import date

SMALL = ('බිංදුව','එක','දෙක','තුන','හතර','පහ','හය','හත','අට','නවය',
         'දහය','එකොළහ','දොළහ','දහතුන','දාහතර','පහළොව','දහසය','දාහත','දහඅට','දහනවය')
TENS = {20:'විස්ස',30:'තිහ',40:'හතළිහ',50:'පනහ',60:'හැට',70:'හැත්තෑව',80:'අසූව',90:'අනූව'}
PREFIX = {20:'විසි',30:'තිස්',40:'හතළිස්',50:'පනස්',60:'හැට',70:'හැත්තෑ',80:'අසූ',90:'අනූ'}
HUNDREDS = ('','එකසිය','දෙසිය','තුන්සිය','හාරසිය','පන්සිය','හයසිය','හත්සිය','අටසිය','නවසිය')
SCALES = ((10**9,'බිලියන'),(10**7,'කෝටි'),(10**5,'ලක්ෂ'),(1000,'දහස්'))
MONTHS = ('ජනවාරි','පෙබරවාරි','මාර්තු','අප්‍රේල්','මැයි','ජූනි','ජූලි','අගෝස්තු','සැප්තැම්බර්','ඔක්තෝබර්','නොවැම්බර්','දෙසැම්බර්')

def integer_words(n):
    if n < 0:
        return 'ඍණ ' + integer_words(-n)
    if n < 20:
        return SMALL[n]
    if n < 100:
        t,r = divmod(n,10)
        return TENS[t*10] if not r else PREFIX[t*10]+' '+SMALL[r]
    if n < 1000:
        h,r = divmod(n,100)
        return HUNDREDS[h]+' '+integer_words(r) if r else ('සියය' if h==1 else HUNDREDS[h]+'ය')
    for scale, label in SCALES:
        if n >= scale:
            q,r = divmod(n,scale)
            if scale==1000:
                lead = {1:'එක් දහස්',2:'දෙදහස්',3:'තුන්දහස්',4:'හාරදහස්',5:'පන්දහස්',6:'හයදහස්',7:'හත්දහස්',8:'අටදහස්',9:'නවදහස්'}.get(q,integer_words(q)+' දහස්')
                if not r and q==1:
                    return 'දහස'
                if not r and q in PREFIX:
                    return PREFIX[q]+' දහස'
                return lead+(' '+integer_words(r) if r else '')
            if scale==100000 and q==1 and r:
                return 'එක් ලක්ෂ '+integer_words(r)
            if q==1 and not r:
                return {100000:'ලක්ෂයක්',10000000:'කෝටියක්',1000000000:'බිලියනයක්'}[scale]
            return label+' '+integer_words(q)+(' '+integer_words(r) if r else '')
    raise ValueError('Unsupported number')

# Large-scale amounts are spoken from largest to smallest, with local lakh/crore units.
def ordinal_words(n):
    if n == 1:
        return 'පළමු'
    if n in (2, 3, 4):
        return {2:'දෙවන',3:'තුන්වන',4:'සිව්වන'}[n]
    if 20 <= n < 100 and n % 10 == 0:
        return PREFIX[n]+' වන'
    if n >= 100 and n % 100 and n % 100 in PREFIX:
        return integer_words(n - n % 100).removesuffix('ය')+' '+PREFIX[n % 100]+' වන'
    return integer_words(n)+' වන'

def number_words(raw):
    raw = raw.replace(',','')
    if raw.startswith('-'):
        return 'ඍණ '+number_words(raw[1:])
    if '.' in raw:
        whole, fraction = raw.split('.',1)
        return integer_words(int(whole or 0))+' දශම '+' '.join(SMALL[int(d)] for d in fraction)
    if len(raw)>1 and raw.startswith('0'):
        return ' '.join(SMALL[int(d)] for d in raw)
    return integer_words(int(raw))

NUM = r'(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?'
def currency(match):
    raw = match.group(1).replace(',','')
    whole, dot, fraction = raw.partition('.')
    if dot and len(fraction)<=2:
        cents = int(fraction.ljust(2,'0'))
        return 'රුපියල් '+integer_words(int(whole))+(' සහ ශත '+integer_words(cents) if cents else '')
    return 'රුපියල් '+number_words(raw)

def iso_date(m):
    y,mo,d = map(int,m.groups())
    try:
        date(y,mo,d)
    except ValueError:
        return m.group(0)
    return integer_words(y)+' වසරේ '+MONTHS[mo-1]+' '+integer_words(d)+' වැනිදා'

# Restore only reviewed, unambiguous spellings when upstream text already
# lacks a conjunct joiner. Never insert ZWJ between arbitrary consonants.
_KNOWN_WORDS = {
    'මංගල්ය': 'මංගල්‍ය',
    'ශ්රී': 'ශ්‍රී',
    'වෛද්ය': 'වෛද්‍ය',
    'වික්රමසිංහ': 'වික්‍රමසිංහ',
    'ප්රදානය': 'ප්‍රදානය',
    'ජනමාධ්ය': 'ජනමාධ්‍ය',
    'අමාත්යාංශ': 'අමාත්‍යාංශ',
    'ප්රකාශ': 'ප්‍රකාශ',
    'ප්රවෘත්ති': 'ප්‍රවෘත්ති',
    'ප්රතිශත': 'ප්‍රතිශත',
    'ප්රධාන': 'ප්‍රධාන',
    'ක්රීඩා': 'ක්‍රීඩා',
    'ක්රියාත්මක': 'ක්‍රියාත්මක',
    'සෞඛ්ය': 'සෞඛ්‍ය',
    'විද්යා': 'විද්‍යා',
    'රාජ්ය': 'රාජ්‍ය',
}
def repair_known_spellings(text):
    for wrong, correct in _KNOWN_WORDS.items():
        text = re.sub(r'(?<![\u0d80-\u0dff\u200d\u200c])'+re.escape(wrong), correct, text)
    return text

def normalize(text):
    # ZWJ is part of Sinhala conjunct spelling. Do not remove either joiner.
    text = unicodedata.normalize('NFC', text)
    text = repair_known_spellings(text)
    text = ''.join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)
    for a,b in [('පෙ.ව.','පෙරවරු '),('ප.ව.','පස්වරු '),('කි.මී.','කිලෝමීටර් '),
                ('කි.ග්‍රෑ.','කිලෝග්‍රෑම් '),('ඇ.ඩො.','ඇමරිකානු ඩොලර් ')]:
        text = text.replace(a,b)
    text = re.sub(r'(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)',iso_date,text)
    text = re.sub(r'(අද|ඊයේ|හෙට)\s*\((0?[1-9]|[12]\d|3[01])\)',lambda m:m[1]+', '+integer_words(int(m[2]))+' වැනිදා,',text)
    text = re.sub(r'සියයට\s*('+NUM+r')\s*%',lambda m:'සියයට '+number_words(m[1]),text)
    text = re.sub(r'(?:රුපියල්|රු\.?|LKR|Rs\.?)\s*('+NUM+r')(?![\d,])',currency,text,flags=re.I)
    text = re.sub(r'(?<!\d)('+NUM+r')\s*(?:LKR|රුපියල්|රු\.)(?!\w)',currency,text,flags=re.I)
    text = re.sub(r'('+NUM+r')\s*%',lambda m:'සියයට '+number_words(m[1]),text)
    text = re.sub(r'(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)',lambda m:integer_words(int(m[1]))+('ට' if int(m[2]) == 0 else ' පසු වී විනාඩි '+integer_words(int(m[2]))+'ට'),text)
    text = re.sub(r'\b(?:USD|US\$)\s*('+NUM+r')',lambda m:'ඇමරිකානු ඩොලර් '+number_words(m[1]),text,flags=re.I)
    text = re.sub(r'(?<![\d.,])([0-9]+)\s*(?:වැනි|වන)(?![\u0d80-\u0dff])', lambda m: ordinal_words(int(m[1])), text)
    text = re.sub(r'(?<!\d)('+NUM+r')(?!\d)',lambda m:number_words(m[1]),text)
    for a,b in [('LKR','රුපියල්'),('USD','ඇමරිකානු ඩොලර්'),('CBSL','ශ්‍රී ලංකා මහ බැංකුව')]:
        text = re.sub(r'\b'+a+r'\b',b,text)
    # Number plus a separated Sinhala genitive suffix is a common publisher spelling.
    text = re.sub(r'(?<=[\u0d80-\u0dff])\s+ක(?=\s+(?:මුදලක්|වටිනාකමක්|වර්ධනයක්|අඩුවීමක්|වැඩිවීමක්|ප්‍රමාණයක්|අගයක්))', 'ක', text)
    return re.sub(r'\s+',' ',text).strip()
