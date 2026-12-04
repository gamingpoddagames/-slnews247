"""Compare Sinhala-specific models on the same previously sourced news facts.
No fallback to the rejected voice, no publishing or account access.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = ('ශ්‍රී ජයවර්ධනපුර මහ රෝහලේ නව සභාපතිවරයා ලෙස '
          'විශේෂඥ වෛද්‍ය කුමාර වික්‍රමසිංහ මහතා පත් කර තිබෙනවා. '
          'ඒ සඳහා වූ පත්වීම් ලිපිය දෙසැම්බර් හතර වැනිදා පස්වරුවේ '
          'සෞඛ්‍ය හා ජනමාධ්‍ය අමාත්‍යාංශයේදී ප්‍රදානය කෙරුණා.')
MODELS = {
    'F1': ('dialoglk/SinhalaVITS-TTS-F1', '0a695a7', 'Nipunika_210000.pth', 'Nipunika_config.json'),
    'F2': ('dialoglk/SinhalaVITS-TTS-F2', 'db11f51', 'Sanuki_190000.pth', 'Sanuki_config.json'),
}
SOURCE = 'https://www.lankadeepa.lk/latest_news/ජයවර්ධනපුර-රෝහලට-නව-සභාපතිවරයෙක්/1-701581'

def coqui_voice(model, dest):
    from huggingface_hub import hf_hub_download
    from TTS.utils.synthesizer import Synthesizer
    import torch
    torch.set_num_threads(4)
    repo, revision, weights, config = MODELS[model]
    model_path = hf_hub_download(repo, weights, revision=revision)
    config_path = hf_hub_download(repo, config, revision=revision)
    romanizer_path = hf_hub_download(repo, 'romanizer.py', revision=revision)
    sys.path.insert(0, str(Path(romanizer_path).parent))
    from romanizer import sinhala_to_roman
    synth = Synthesizer(tts_checkpoint=model_path, tts_config_path=config_path, use_cuda=False)
    # Keep the spoken script intact, let the native model determine prosody.
    synth.save_wav(synth.tts(sinhala_to_roman(SCRIPT)), str(dest))

def piper_voice(dest):
    from huggingface_hub import hf_hub_download
    from piper import PiperVoice
    import wave
    repo = 'chaturadilan/dilu-tts'
    model = hf_hub_download(repo, 'onnx/si_LK-dilu-medium.onnx')
    config = hf_hub_download(repo, 'onnx/si_LK-dilu-medium.onnx.json')
    voice = PiperVoice.load(model, config_path=config)
    with wave.open(str(dest), 'wb') as out:
        voice.synthesize_wav(SCRIPT, out)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', choices=['F1','F2','Dilu'], required=True)
    args = parser.parse_args()
    output = Path('output/voice_comparison') / args.model
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / 'raw.wav'
        if args.model == 'Dilu':
            piper_voice(raw)
        else:
            coqui_voice(args.model, raw)
        if not raw.is_file() or raw.stat().st_size < 10000:
            raise RuntimeError('Voice output missing')
        # Keep native pitch and speed; only adjust loudness.
        mp3 = output / (args.model + '.mp3')
        subprocess.run(['ffmpeg','-y','-v','error','-i',str(raw),'-af',
                        'loudnorm=I=-16:TP=-1.5:LRA=7','-ar','44100','-c:a','libmp3lame','-b:a','128k',str(mp3)], check=True, timeout=60)
    if mp3.stat().st_size < 10000:
        raise RuntimeError('MP3 output missing')
    (output / 'script.txt').write_text(SCRIPT, encoding='utf-8')
    (output / 'provenance.json').write_text(json.dumps({'model': args.model, 'source': SOURCE, 'published': False}, ensure_ascii=False), encoding='utf-8')
    print('Generated', args.model, mp3.stat().st_size, 'bytes')

if __name__ == '__main__':
    main()
