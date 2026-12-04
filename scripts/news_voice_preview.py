"""Render one fresh real story through production code; never publish it."""
import json
import os
import time
from pathlib import Path
from fast_news import collect, publishable
from animated_bulletin import narration_for, render_bulletin
from voice import create_voice

def main():
    os.environ['NEWS_REQUIRE_REAL_MEDIA'] = 'true'
    os.environ['NEWS_ALLOW_FACTUAL_GRAPHICS'] = 'true'
    articles, _ = collect(time.time())
    output = Path('output/news_voice_preview')
    output.mkdir(parents=True, exist_ok=True)
    for article in articles:
        if not publishable(article):
            continue
        try:
            script = narration_for(article)
            if len(script) < 90:
                continue
            render_bulletin(article, str(output / 'sample.mp4'))
            (output / 'script.txt').write_text(script, encoding='utf-8')
            (output / 'source.json').write_text(json.dumps(article, ensure_ascii=False, indent=2), encoding='utf-8')
            return
        except Exception as exc:
            print('Preview candidate failed:', type(exc).__name__)
    raise RuntimeError('No verified fresh story could be rendered with narration')

if __name__ == '__main__':
    main()
