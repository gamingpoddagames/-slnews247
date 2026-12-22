"""Production Sinhala narration: M1 trial with selectable Oshadi V2."""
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
    from newsroom_speech import conversational
    return normalize(conversational(clean_text(text)))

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

@lru_cache(maxsize=1)
def _load_m1():
    from huggingface_hub import hf_hub_download
    from TTS.utils.synthesizer import Synthesizer
    import importlib.util
    import torch
    torch.set_num_threads(min(4, os.cpu_count() or 1))
    repo = 'dialoglk/SinhalaVITS-TTS-M1'
    revision = '033d0ed'
    model = hf_hub_download(repo, 'Sanjaya_170000.pth', revision=revision)
    config = hf_hub_download(repo, 'Sanjaya_config.json', revision=revision)
    romanizer = hf_hub_download(repo, 'romanizer.py', revision=revision)
    spec = importlib.util.spec_from_file_location('m1_romanizer', romanizer)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return Synthesizer(tts_checkpoint=model, tts_config_path=config, use_cuda=False), module.sinhala_to_roman

def m1_pronunciation(text, romanize):
    # Speech-only spelling for the reported conjunct. Preserve public text.
    text = re.sub(r'මංගල්‍ය', 'මංගල්ය', text)
    return romanize(text)

class _PiperV4:
    output_sample_rate = 22050
    def __init__(self, role):
        self.role = role
        self.tts_model = None
    def tts(self, text):
        import soundfile as sf
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / 'voice.wav'
            model = Path(os.environ['SLNEWS_V4_MODELS']) / f'si_LK-{self.role}-medium.onnx'
            subprocess.run(['python', '-m', 'piper', '-m', str(model), '-f', str(raw)],
                           input=text+'\n', text=True, check=True, timeout=90)
            samples, rate = sf.read(str(raw), dtype='float32')
            if rate != self.output_sample_rate:
                raise RuntimeError(f'Unexpected Piper sample rate: {rate}')
            return samples

def create_voice(script, output_file, timing_path=None):
    script = spoken_text(script)
    if not script:
        return False
    output = Path(output_file)
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        male = os.getenv('SLNEWS_VOICE', 'm1').lower() == 'm1'
        v4 = os.getenv('SLNEWS_VOICE', '').lower() in ('v4-ashoka', 'v4-dilu')
        if v4:
            male = False
            synth, convert = _PiperV4(os.environ['SLNEWS_VOICE'].lower().split('-')[1]), lambda s: s
        else:
            synth, convert = _load_m1() if male else (_load_oshadi(), lambda s: s)
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / 'raw.wav'
            import numpy as np
            import soundfile as sf
            from newsroom_speech import phrasing
            rate = int(synth.output_sample_rate)
            segments = []
            timing = []
            cursor = 0
            model = synth.tts_model
            # Modest native duration control, not artificial pitch shifting.
            if hasattr(model, 'length_scale'):
                model.length_scale = 1.035
            for unit, pause in phrasing(script):
                waveform = np.asarray(synth.tts(m1_pronunciation(unit, convert) if male else convert(unit)), dtype=np.float32).reshape(-1)
                if not len(waveform) or not np.isfinite(waveform).all():
                    raise RuntimeError('Invalid Narration sentence audio')
                peak = float(np.max(np.abs(waveform)))
                if peak < 0.005:
                    raise RuntimeError('Narration sentence is silent')
                # Coqui appends silence to each synthesis. Trim only outer
                # silence, retaining 90ms around quiet consonants.
                active = np.flatnonzero(np.abs(waveform) > max(0.0015, peak * 0.008))
                if not len(active):
                    raise RuntimeError('Narration sentence has no active speech')
                margin = int(rate * 0.14)
                waveform = waveform[max(0, int(active[0])-margin):min(len(waveform), int(active[-1])+margin+1)]
                begin=cursor
                silence=np.zeros(int(rate*pause),dtype=np.float32)
                timing.append({"text":unit,"start":begin/rate,"end":(begin+len(waveform))/rate})
                cursor+=len(waveform)+len(silence)
                segments.extend((waveform,silence))
            if not segments:
                raise RuntimeError('Narration produced no phrases')
            sf.write(str(raw), np.concatenate(segments), rate, subtype='PCM_16')
            if not raw.is_file() or raw.stat().st_size < 10000:
                raise RuntimeError('Narration produced no audio')
            encoded = Path(tmp) / 'master.mp3'
            subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', str(raw),
                            '-af', ('highpass=f=65,asetrate='+str(round(rate*2**(-1.5/12)))+',aresample='+str(rate)+',atempo='+str(1/2**(-1.5/12))+',equalizer=f=180:t=q:w=1:g=2,acompressor=threshold=0.12:ratio=2.5,loudnorm=I=-13:TP=-1.5:LRA=5' if v4 and synth.role=='ashoka' else 'highpass=f=65,equalizer=f=2600:t=q:w=1.1:g=1.0,loudnorm=I=-16:TP=-1.5:LRA=7'),
                            '-ar', '44100', '-c:a', 'libmp3lame', '-b:a', '128k',
                            str(encoded)], check=True, timeout=60)
            if encoded.stat().st_size < 10000:
                raise RuntimeError('Narration output too short')
            output.write_bytes(encoded.read_bytes())
            if timing_path is not None:
                import json
                Path(timing_path).write_text(json.dumps(timing,ensure_ascii=False))
        print('Sinhala narration engine:', ('Sinhala Voice V4 ' + synth.role) if v4 else ('M1 Sanjaya' if male else 'Oshadi V2'))
        return True
    except Exception as exc:
        print('Sinhala narration failed:', type(exc).__name__, str(exc)[:300])
        return False  # Never silently substitute a rejected voice.

if __name__ == '__main__':
    print(create_voice('ලෝකයේ නවතම පුවත් සඳහා අප සමඟ රැඳී සිටින්න.', 'output/test.mp3'))
