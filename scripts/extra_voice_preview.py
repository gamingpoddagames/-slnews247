"""Private comparisons of additional Sinhala voices; never publishes."""
import argparse
import subprocess
from pathlib import Path
from scripts.voice_model_comparison import SCRIPT

def master(raw, output):
    subprocess.run(['ffmpeg','-y','-v','error','-i',str(raw),'-af',
                    'loudnorm=I=-16:TP=-1.5:LRA=7','-ar','44100',
                    '-c:a','libmp3lame','-b:a','128k',str(output)],
                   check=True, timeout=90)
    if output.stat().st_size < 10000:
        raise RuntimeError('Missing audio')
    raw.unlink()

def oshadi(output):
    import torch
    from huggingface_hub import hf_hub_download
    from TTS.utils.synthesizer import Synthesizer
    torch.set_num_threads(4)
    repo = 'tharindumihi/tts-si-female-vits-v2'
    weights = hf_hub_download(repo, 'tts-si-female-vits-v2_124000.pth')
    config = hf_hub_download(repo, 'config.json')
    synth = Synthesizer(tts_checkpoint=weights, tts_config_path=config, use_cuda=False)
    raw = output / 'Oshadi-V2.wav'
    synth.save_wav(synth.tts(SCRIPT), str(raw))
    master(raw, output / 'Oshadi-V2.mp3')

def multi(output):
    import re
    import TTS.tts.utils.text.cleaners as cleaners
    cleaners.sinhala_cleaners = lambda text: re.sub(r'\s+', ' ', re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', text)).strip()
    import torch
    import soundfile as sf
    from huggingface_hub import hf_hub_download
    from TTS.tts.configs.vits_config import VitsConfig
    from TTS.tts.models.vits import Vits
    from TTS.tts.utils.text import TTSTokenizer
    from TTS.tts.utils.speakers import SpeakerManager
    from TTS.utils.audio import AudioProcessor
    from safetensors.torch import load_file
    torch.set_num_threads(4)
    repo = 'deathlegionteam/sinhala-tts-vits'
    config = VitsConfig()
    config.load_json(hf_hub_download(repo, 'config.json'))
    ap = AudioProcessor.init_from_config(config)
    tokenizer, config = TTSTokenizer.init_from_config(config)
    config.speakers_file = hf_hub_download(repo, 'speakers.json')
    manager = SpeakerManager.init_from_config(config)
    if manager is None or not manager.num_speakers:
        manager = SpeakerManager()
        manager.load_ids_from_file(config.speakers_file)
    model = Vits(config, ap, tokenizer, manager)
    model.load_state_dict(load_file(hf_hub_download(repo, 'sinhala_tts_vits_model.safetensors')), strict=False)
    model.eval()
    speakers = ['oshadi','mettananda','pn_sin_01','sin_01','sin_2241','sin_2282','sin_3531','sin_3688','sin_3976','sin_4191','sin_4499','sin_5681','sin_6314','sin_6897','sin_7183','sin_9228']
    successful = 0
    for i, speaker in enumerate(speakers, 1):
        try:
            with torch.inference_mode():
                wav = model.synthesize(SCRIPT, config=config, speaker=speaker)['wav']
            raw = output / f'{i:02d}-{speaker}.wav'
            sf.write(raw, wav, config.audio.sample_rate)
            master(raw, raw.with_suffix('.mp3'))
            successful += 1
        except Exception as exc:
            print('Speaker unavailable:', speaker, type(exc).__name__, str(exc)[:300])
    if not successful:
        raise RuntimeError('No multi-voice samples generated')

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', choices=['Oshadi-V2','Multi16'], required=True)
    args = parser.parse_args()
    output = Path('output/extra_voice') / args.model
    output.mkdir(parents=True, exist_ok=True)
    (output / 'script.txt').write_text(SCRIPT, encoding='utf-8')
    (oshadi if args.model == 'Oshadi-V2' else multi)(output)

if __name__ == '__main__':
    main()
