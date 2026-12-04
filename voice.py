"""Sri Lankan Sinhala newsroom speech, with sentence-level delivery and audio mastering."""
import asyncio
import os
import re
import subprocess
import tempfile
from pathlib import Path
from gtts import gTTS
from utils import clean_text

VOICE_LANG = "si"
VOICE_NAME = "si-LK-ThiliniNeural"

# Only unambiguous abbreviations; never change reported facts or names.
def spoken_text(text):
    text = clean_text(text)
    for a, b in (('රු.', 'රුපියල් '), ('පෙ.ව.', 'පෙරවරු '), ('ප.ව.', 'පස්වරු '),
                 ('කි.මී.', 'කිලෝමීටර් '), ('%', ' සියයට')):
        if a != '%':
            text = text.replace(a, b)
    # Sinhala reads the percentage marker before its number.
    text = re.sub(r'(\d+(?:[.,]\d+)?)\s*%', r'සියයට \1', text)
    return re.sub(r'\s+', ' ', text).strip()

def sentence_units(script):
    return [s.strip() for s in re.split(r'(?<=[.!?।])\s+', spoken_text(script)) if s.strip()]

async def _neural(sentence, output):
    import edge_tts
    voice = os.getenv('SLNEWS_VOICE', VOICE_NAME)
    await edge_tts.Communicate(sentence, voice, rate='-8%', pitch='-2Hz').save(str(output))

async def _neural_batch(units, files):
    # Keep voice consistent across the entire bulletin; bound concurrent calls.
    gate = asyncio.Semaphore(2)
    async def one(unit, path):
        async with gate:
            await asyncio.wait_for(_neural(unit, path), timeout=30)
    await asyncio.gather(*(one(unit, path) for unit, path in zip(units, files)))

def _google_batch(units, files):
    for unit, path in zip(units, files):
        gTTS(text=unit, lang=VOICE_LANG, slow=False, timeout=(5, 20)).save(str(path))

def _master(files, output, neural):
    args = ['ffmpeg', '-y', '-loglevel', 'error']
    for path in files:
        args += ['-i', str(path)]
    filters = []
    for i in range(len(files)):
        pause = 0.38 if i == 0 else 0.26
        chain = 'aresample=44100,aformat=sample_fmts=fltp:channel_layouts=mono'
        if not neural:
            chain += ',atempo=0.94'
        filters.append(f'[{i}:a]{chain},apad=pad_dur={pause}[a{i}]')
    filters.append(''.join(f'[a{i}]' for i in range(len(files))) +
                   f'concat=n={len(files)}:v=0:a=1,highpass=f=75,equalizer=f=180:t=q:w=1:g=1.2,equalizer=f=3000:t=q:w=1:g=1.2,loudnorm=I=-16:TP=-1.5:LRA=7[out]')
    args += ['-filter_complex', ';'.join(filters), '-map', '[out]', '-ar', '44100',
             '-ac', '1', '-c:a', 'libmp3lame', '-b:a', '128k', str(output)]
    subprocess.run(args, check=True, timeout=60, capture_output=True)

def create_voice(script, output_file):
    units = sentence_units(script)
    if not units:
        return False
    output = Path(output_file)
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp) / f'{i}.mp3' for i in range(len(units))]
            neural = False
            try:
                asyncio.run(_neural_batch(units, files))
                neural = all(p.is_file() and p.stat().st_size > 1000 for p in files)
            except Exception as exc:
                print('Neural Sinhala voice unavailable:', type(exc).__name__)
            if not neural:
                _google_batch(units, files)
            _master(files, output, neural)
            print('Sinhala narration engine:', 'Thilini neural' if neural else 'Google TTS fallback')
        return output.is_file() and output.stat().st_size > 1000
    except Exception as exc:
        print('Voice generation failed:', type(exc).__name__)
        return False

if __name__ == '__main__':
    print(create_voice('ලෝකයේ නවතම පුවත් සඳහා අප සමඟ රැඳී සිටින්න.', 'output/test.mp3'))
