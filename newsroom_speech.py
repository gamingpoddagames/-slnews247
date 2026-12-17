"""Speech-only newsroom phrasing, never changes published copy."""
import re

# Restrict changes to the sentence endings, not quoted or uncertain statements.
ENDINGS = (
    ('සිදු කෙරිණි', 'සිදු කෙරුණා'),
    ('සිදු කර ඇත', 'සිදු කර තිබෙනවා'),
    ('පත් කර ඇත', 'පත් කර තිබෙනවා'),
    ('නිකුත් කර ඇත', 'නිකුත් කර තිබෙනවා'),
    ('පැවැත්විණි', 'පැවැත්වුණා'),
    ('අනාවරණය විය', 'අනාවරණය වුණා'),
    ('තහවුරු විය', 'තහවුරු වුණා'),
    ('සඳහන් කළේය', 'සඳහන් කළා'),
    ('ප්‍රකාශ කළේය', 'ප්‍රකාශ කළා'),
)
def conversational(text):
    # Only the exact appointment formula is rewritten; all facts, including
    # the date, the recipient and the place, stay present.
    text = re.sub(
        r'([^.!?]+?) ලෙස පත් කරනු ලැබූ ([^.!?]+?) වෙත ඊට අදාළ පත්වීම් ලිපිය ප්‍රදානය කිරීම ([^.!?]+?) සිදු කෙරිණි\.',
        lambda m: (m[1].strip()+' ලෙස '+m[2].strip()+' පත් කර තිබෙනවා. '
                   +'අදාළ පත්වීම් ලිපිය '+m[3].strip()+' ප්‍රදානය කෙරුණා.'),
        text)
    for old,new in ENDINGS:
        text = re.sub(re.escape(old)+r'(?=[.!?]|$)', new, text)
    return text

# Only routine publisher promotion/attribution, not factual references to a broadcaster.
_PUBLISHER = r'(?:අද දෙරණ|දෙරණ|සියත(?: පුවත්)?|හිරු(?: පුවත්)?|නිව්ස් ෆස්ට්|නෙත්(?: නිවුස්| පුවත්)?|ස්වාධීන රූපවාහිනී(?: පුවත්)?|ITN News|Newsfirst|Ada Derana|Siyatha News|Hiru News|Neth News)'
def neutral_news_copy(text):
    text = re.sub(r'^\s*'+_PUBLISHER+r'\s*(?:[:|–—])\s*', '', text, flags=re.I)
    text = re.sub(_PUBLISHER+r'\s+(?:වාර්තා කරන පරිදි|වාර්තා කළ පරිදි|වාර්තා කරන ආකාරයට|වාර්තා අනුව)', 'මාධ්‍ය වාර්තා අනුව', text, flags=re.I)
    text = re.sub(r'(?:^|(?<=[.!?]))\s*(?:වැඩි විස්තර|සම්පූර්ණ පුවත)\s+'+_PUBLISHER+r'[^.!?]*[.!?]', ' ', text, flags=re.I)
    return re.sub(r'\s+', ' ', text).strip()

def phrasing(text):
    # Synthesize complete sentences. Commas and semicolons stay inside the
    # sentence so the model controls natural prosody without inserted breaks.
    pieces = re.split(r'(?<=[.!?।])\s+', text.strip())
    return [(p.strip(), .30) for p in pieces if p.strip()]
