"""Prepare offline editorial review copies of new reels, never upload to a platform."""
from pathlib import Path
import json
from youtube_cta import render

def main():
    source = Path('output/reels')
    output = Path('output/shorts_previews')
    if not source.is_dir():
        return
    results = []
    for video in sorted(source.glob('*.mp4'))[:3]:
        try:
            destination = render(video, output / video.name)
            results.append({'file':destination.name,'status':'offline_preview'})
        except Exception as exc:
            results.append({'file':video.name,'status':'error','reason':type(exc).__name__})
    if results:
        output.mkdir(parents=True,exist_ok=True)
        (output / 'review.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    print('Offline previews:',sum(r['status']=='offline_preview' for r in results))
if __name__=='__main__':
    main()
