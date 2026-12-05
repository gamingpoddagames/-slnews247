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

def phrasing(text):
    # Keep punctuation-driven pauses and avoid arbitrary word-count slicing.
    pieces = re.split(r'(?<=[.!?।;,])\s+', text)
    return [(p.strip(), 0.48 if p.rstrip().endswith(('.', '!', '?','।')) else (0.28 if p.rstrip().endswith(';') else 0.19))
            for p in pieces if p.strip()]
