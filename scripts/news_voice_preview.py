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
    # An explicitly synthetic number-reading check, separate from real news.
    from voice import spoken_text
    number_check = 'රුපියල් 2,500.50 ක මුදලක්. රුපියල් 150,000 ක වටිනාකමක්. 5.25% ක වර්ධනයක්.'
    (output / 'number_test_script.txt').write_text(spoken_text(number_check), encoding='utf-8')
    if not create_voice(number_check, str(output / 'number_test.mp3')):
        raise RuntimeError('Oshadi numeric speech preview failed')
    # Regression sample: exactly the same story the owner reviewed earlier.
    # This is a private pronunciation test, not a new news publication.
    spelling_check = ('ශ්‍රී ජයවර්ධනපුර මහ රෝහලේ නව සභාපතිවරයා ලෙස විශේෂඥ වෛද්‍ය කුමාර වික්‍රමසිංහ මහතා පත් කර තිබෙනවා. '
                      'ඒ මහතාට අදාළ පත්වීම් ලිපිය අද, හතර වැනිදා පස්වරුවේ, සෞඛ්‍ය හා ජනමාධ්‍ය අමාත්‍යාංශයේදී ප්‍රදානය කෙරුණා.')
    spoken = spoken_text(spelling_check)
    assert spoken == spelling_check, 'Correct Sinhala spelling changed'
    (output / 'corrected_script.txt').write_text(spoken, encoding='utf-8')
    if not create_voice(spelling_check, str(output / 'corrected_script.mp3')):
        raise RuntimeError('Corrected Sinhala pronunciation sample failed')
    for article in articles:
        if not publishable(article):
            continue
        try:
            script = narration_for(article)
            if len(script) < 90:
                continue
            render_bulletin(article, str(output / 'sample.mp4'))
            (output / 'script.txt').write_text(script, encoding='utf-8')
            (output / 'spoken_script.txt').write_text(spoken_text(script), encoding='utf-8')
            (output / 'source.json').write_text(json.dumps(article, ensure_ascii=False, indent=2), encoding='utf-8')
            return
        except Exception as exc:
            print('Preview candidate failed:', type(exc).__name__)
    raise RuntimeError('No verified fresh story could be rendered with narration')

if __name__ == '__main__':
    main()
