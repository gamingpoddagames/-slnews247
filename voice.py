"""Production Sinhala narration: the owner-selected SinhalaVITS F2 only."""
import os
import re
import subprocess
import tempfile
import sys
from functools import lru_cache
from pathlib import Path
from utils import clean_text

VOICE_NAME = 'dialoglk/SinhalaVITS-TTS-F2'
VOICE_REVISION = 'db11f51'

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


@lru_cache(maxsize=1)
def _load_f2():
    from huggingface_hub import hf_hub_download
    from TTS.utils.synthesizer import Synthesizer
    import torch
    torch.set_num_threads(min(4, os.cpu_count() or 1))
    model = hf_hub_download(VOICE_NAME, 'Sanuki_190000.pth', revision=VOICE_REVISION)
    config = hf_hub_download(VOICE_NAME, 'Sanuki_config.json', revision=VOICE_REVISION)
    romanizer = hf_hub_download(VOICE_NAME, 'romanizer.py', revision=VOICE_REVISION)
    sys.path.insert(0, str(Path(romanizer).parent))
    from romanizer import sinhala_to_roman
    return Synthesizer(tts_checkpoint=model, tts_config_path=config, use_cuda=False), sinhala_to_roman

def create_voice(script, output_file):
    script = spoken_text(script)
    if not script:
        return False
    output = Path(output_file)
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        synth, romanize = _load_f2()
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / 'raw.wav'
            # Use exactly the same inference method as the approved F2 comparison.
            synth.save_wav(synth.tts(romanize(script)), str(raw))
            if not raw.is_file() or raw.stat().st_size < 10000:
                raise RuntimeError('F2 produced no audio')
            encoded = Path(tmp) / 'master.mp3'
            subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', str(raw),
                            '-af', 'loudnorm=I=-16:TP=-1.5:LRA=7',
                            '-ar', '44100', '-c:a', 'libmp3lame', '-b:a', '128k',
                            str(encoded)], check=True, timeout=60)
            if encoded.stat().st_size < 10000:
                raise RuntimeError('F2 output too short')
            output.write_bytes(encoded.read_bytes())
        print('Sinhala narration engine: SinhalaVITS F2 (Sanuki)')
        return True
    except Exception as exc:
        print('F2 narration failed:', type(exc).__name__, str(exc)[:300])
        return False  # Never silently substitute a rejected voice.

if __name__ == '__main__':
    print(create_voice('ලෝකයේ නවතම පුවත් සඳහා අප සමඟ රැඳී සිටින්න.', 'output/test.mp3'))
