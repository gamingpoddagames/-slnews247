"""Production Sinhala narration: owner-selected Oshadi V2 only."""
import os
import re
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from utils import clean_text

VOICE_NAME = 'tharindumihi/tts-si-female-vits-v2'
VOICE_REVISION = 'fb270541cc69e907857a5e9bf49a02996e897528'

def spoken_text(text):
    from sinhala_speech import normalize
    return normalize(clean_text(text))

def sentence_units(script):
    return [s.strip() for s in re.split(r'(?<=[.!?।])\s+', spoken_text(script)) if s.strip()]


@lru_cache(maxsize=1)
def _load_oshadi():
    from huggingface_hub import hf_hub_download
    from TTS.utils.synthesizer import Synthesizer
    import torch
    torch.set_num_threads(min(4, os.cpu_count() or 1))
    model = hf_hub_download(VOICE_NAME, 'tts-si-female-vits-v2_124000.pth', revision=VOICE_REVISION)
    config = hf_hub_download(VOICE_NAME, 'config.json', revision=VOICE_REVISION)
    return Synthesizer(tts_checkpoint=model, tts_config_path=config, use_cuda=False)

def create_voice(script, output_file):
    script = spoken_text(script)
    if not script:
        return False
    output = Path(output_file)
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        synth = _load_oshadi()
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / 'raw.wav'
            # Use native Sinhala text, exactly as in the approved Oshadi comparison.
            synth.save_wav(synth.tts(script), str(raw))
            if not raw.is_file() or raw.stat().st_size < 10000:
                raise RuntimeError('Oshadi produced no audio')
            encoded = Path(tmp) / 'master.mp3'
            subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', str(raw),
                            '-af', 'loudnorm=I=-16:TP=-1.5:LRA=7',
                            '-ar', '44100', '-c:a', 'libmp3lame', '-b:a', '128k',
                            str(encoded)], check=True, timeout=60)
            if encoded.stat().st_size < 10000:
                raise RuntimeError('Oshadi output too short')
            output.write_bytes(encoded.read_bytes())
        print('Sinhala narration engine: Oshadi V2')
        return True
    except Exception as exc:
        print('Oshadi narration failed:', type(exc).__name__, str(exc)[:300])
        return False  # Never silently substitute a rejected voice.

if __name__ == '__main__':
    print(create_voice('ලෝකයේ නවතම පුවත් සඳහා අප සමඟ රැඳී සිටින්න.', 'output/test.mp3'))
