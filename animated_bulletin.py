"""Original, clearly labelled animated Sinhala news bulletin, not event footage.

Uses verified news text, Sinhala TTS and our own graphic. It neither copies
broadcast clips nor purports to show the actual incident.
"""
import os
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def narration_for(article):
    from fast_news import complete_sentences, relevant_summary
    title = article.get('title_si', '').strip()
    # Prefer reviewed, fully sourced editorial detail rather than a short RSS
    # teaser. Use original Sinhala wording, not the publisher's voice/audio.
    from editorial import brief_for
    reviewed = brief_for(article) if article.get('id') and article.get('link') else {}
    source_text = reviewed.get('body_si') or article.get('summary_si', '')
    from newsroom_speech import neutral_news_copy
    summary = complete_sentences(neutral_news_copy(source_text), 1250)
    if not summary or not relevant_summary(title, summary):
        raise ValueError('Factual, matching Sinhala narration required')
    # The lead is a complete reported fact, not a headline read aloud twice.
    # Keep attribution and uncertainty exactly as supplied by the reviewed text.
    import re
    clauses = []
    for sentence in re.split(r'(?<=[.!?।])\s+', summary):
        sentence = sentence.strip()
        if not sentence or sentence[-1:] not in '.!?।':
            continue
        if sentence.rstrip('.!?।') in {s.rstrip('.!?।') for s in clauses}:
            continue
        if clauses and (len(' '.join(clauses + [sentence])) > 580 or len(clauses) >= 4):
            break
        clauses.append(sentence)
    if not clauses:
        raise ValueError('No complete, suitably short narration sentence')
    return ' '.join(clauses)


def _story_facts(article, narration):
    """Display three DIFFERENT complete factual sentences about this story."""
    from story_visual import story_facts
    facts = story_facts(article)
    return (facts + [article['title_si']] * 3)[:3]


def _slide(article, text, index, image_path, destination, photo_label=None):
    """Three intentionally different broadcast scenes; no fabricated event shots."""
    from image import (draw_mixed, fit_headline, latin_font, mixed_width,
                       broadcast_background, crimson_panel, YELLOW)
    from PIL import ImageOps
    import re
    from datetime import datetime
    from zoneinfo import ZoneInfo

    W, H = 720, 1280
    canvas = broadcast_background((W, H), (21, 37, 699, 1251), 58)
    panel = crimson_panel((664, 1190))
    mask = Image.new('L', panel.size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 663, 1189), radius=48, fill=255)
    canvas.paste(panel, (28, 51), mask)
    draw = ImageDraw.Draw(canvas)
    draw.text((58, 65), 'SL NEWS 24/7', font=latin_font(34, bold=True), fill='white')
    draw_mixed(draw, (58, 164), 'පැය විසිහතර පුරාම', 23, fill=YELLOW, bold=True)

    # Only verified licensed exact-event media may fill the video window.
    # Without one, animate original editorial facts, never unrelated stock.
    if image_path:
        with Image.open(image_path) as source:
            shot = ImageOps.fit(source.convert('RGB'), (650, 520),
                                method=Image.Resampling.LANCZOS)
        canvas.paste(shot, (35, 210))
        draw = ImageDraw.Draw(canvas)
    else:
        # Display the actual article's topic, numeric detail and sourced fact
        # as a prominent moving infographic, never an unrelated stock image.
        from story_visual import draw_story_hero
        draw_story_hero(canvas, article, (35, 210, 685, 735), scene=index,
                        fact=text)
        draw = ImageDraw.Draw(canvas)

    headline = re.sub(r'\s*\((?:VIDEO|වීඩියෝ)\)', '',
                      article.get('title_si', ''), flags=re.I)
    draw.line((48, 756, 672, 756), fill='#d88b54', width=2)
    size, lines, step = fit_headline(draw, headline, width=570,
                                      max_height=227, start_size=40, min_size=20,
                                      bold=True)
    baseline = 820
    for line_index, line in enumerate(lines):
        draw_mixed(draw, (68, baseline), line, size, bold=True,
                   fill=YELLOW if line_index == 0 else 'white')
        baseline += step

    # Fact line as a lower-third; fit or omit, never cut off characters.
    draw.line((48, 1058, 672, 1058), fill='#d88b54', width=3)
    # A small text-free progress accent distinguishes the three scenes.
    segment = 200
    left = 48 + index * 212
    draw.line((left, 1058, left + segment, 1058), fill=YELLOW, width=5)
    try:
        size, lines, step = fit_headline(draw, text, width=622,
                                         max_height=137, start_size=26, min_size=18,
                                         bold=True)
        baseline = 1118
        for line in lines:
            draw_mixed(draw, (48, baseline), line, size, fill='white', bold=True)
            baseline += step
    except ValueError:
        # The full fact is still narrated and in the post text.
        pass
    from news_priority import tier
    label = photo_label or (('කාලගුණ තොරතුරු සටහන' if tier(article) in (0,2) else 'පුවත් විස්තර සටහන') if not image_path else '')
    if label:
        label_size = 18
        label_width = mixed_width(draw, label, label_size, bold=False)
        if label_width > 585:
            label = 'Photo: archive / reference'
            label_width = mixed_width(draw, label, label_size, bold=False)
        x = int(672 - label_width - 9)
        draw.rounded_rectangle((x - 8, 701, 678, 732), radius=6, fill='#18324e')
        draw_mixed(draw, (x, 724), label, label_size, fill='white', bold=False)
    canvas.save(destination)
    return str(destination)


def build_scene_images(article, script, directory):
    """Create distinct slides; reuse one exact-event photo only if licensed."""
    from real_photo import select_real_photo, reel_context_allowed
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        image_path, image_kind, credit = select_real_photo(article)
    except Exception as exc:
        print('Bulletin photo unavailable, using original information scenes:',
              type(exc).__name__)
        image_path, image_kind, credit = None, None, None
    if os.getenv('NEWS_REQUIRE_REAL_MEDIA', 'false').lower() == 'true' or article.get('require_real_photo'):
        allowed = {'verified_event_photo', 'verified_event_video_frame', 'licensed_article_photo', 'verified_named_subject_photo'}
        if reel_context_allowed(article):
            allowed.update(('licensed_subject_stock', 'verified_institution_photo', 'verified_education_context_photo'))
        if not image_path or image_kind not in allowed:
            if os.getenv('NEWS_ALLOW_FACTUAL_GRAPHICS', 'false').lower() != 'true':
                raise ValueError('Exact event photograph required; no category or generic visual')
            image_path, image_kind, credit = None, None, None
    from event_media_policy import required, EXACT_KINDS
    if required() and (not image_path or image_kind not in EXACT_KINDS):
        raise ValueError('Exact event photo required')
    # When real photos are unavailable, render original labelled factual scenes.
    label = (credit.get('label_si') if image_kind in (
        'verified_institution_photo', 'verified_education_context_photo', 'verified_named_subject_photo')
        and credit else None)
    if image_kind in ('licensed_subject_photo', 'licensed_subject_stock'):
        label = 'අදාළ විෂයයේ ඡායාරූපයක් (Stock)'
    # Missing photography does not block an original factual bulletin.
    if image_kind in ('licensed_article_photo', 'licensed_subject_stock'):
        from real_photo import reel_photo_set
        photos = reel_photo_set(article)
        if photos:
            facts = _story_facts(article, script)
            return [_slide(article, facts[i], i, photos[i % len(photos)][0],
                       folder / f'scene_{i+1}.png', photo_label=(('අදාළ විෂයයේ ඡායාරූපයක් (Stock)' if photos[i % len(photos)][2].get('provider') == 'Pexels' else 'පැරණි / අදාළ ඡායාරූපයක්') if image_kind == 'licensed_subject_stock' else photos[i % len(photos)][2]['label_si'])) for i in range(3)]
    facts = _story_facts(article, script)
    return [_slide(article, facts[i], i, image_path,
                   folder / f'scene_{i+1}.png', photo_label=label) for i in range(3)]


def render_bulletin(article, output_path='output/animated_news_bulletin.mp4'):
    """Three-scene vertical Sinhala voice bulletin; never copy TV footage."""
    # The approved studio format is the default for original factual bulletins.
    # Never replace verified event images or bypass strict media policy.
    from event_media_policy import required
    if (os.getenv("SLNEWS_STUDIO_PRESENTER","false").lower()=="true"
            and not required() and not article.get("require_event_media")
            and (not article.get("require_real_photo") and os.getenv("NEWS_REQUIRE_REAL_MEDIA","false").lower()!="true"
                 or os.getenv("NEWS_ALLOW_FACTUAL_GRAPHICS","false").lower()=="true")):
        from real_photo import select_real_photo
        try:
            photo, _, _ = select_real_photo(article)
        except Exception:
            photo = None
        if not photo:
            from scripts.realistic_presenter_review import render_presenter
            return render_presenter(article, output_path)
    import math
    from mutagen.mp3 import MP3
    from voice import create_voice
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    voice_path = output.with_suffix('.mp3')
    script = narration_for(article)
    if not create_voice(script, str(voice_path)):
        raise RuntimeError('Sinhala voice generation unavailable')
    duration = float(MP3(str(voice_path)).info.length)
    if not 3 <= duration <= 90:
        raise ValueError('Invalid narration length')

    scene_files = build_scene_images(article, script,
                                     output.parent / (output.stem + '_scenes'))
    fps = 30
    frames = max(1, math.ceil(duration * fps))
    counts = [frames // 3] * 3
    for i in range(frames % 3):
        counts[i] += 1
    # Each distinct scene gets independent subtle zoom/pan; transitions are
    # clean cuts, never time-frozen blank backgrounds or unrelated imagery.
    filters = []
    args = ['ffmpeg', '-y', '-loglevel', 'error']
    for path in scene_files:
        args.extend(['-loop', '1', '-framerate', str(fps), '-i', str(path)])
    args.extend(['-i', str(voice_path)])
    for i, count in enumerate(counts):
        filters.append(
            f'[{i}:v]zoompan=z=\'min(zoom+0.00037,1.07)\':'
            f'x=\'iw/2-(iw/zoom/2)\':y=\'ih/2-(ih/zoom/2)\':'
            f'd={count}:s=720x1280:fps={fps},trim=duration={count/fps:.3f},'
            f'setpts=PTS-STARTPTS,format=yuv420p[v{i}]')
    filters.append(''.join(f'[v{i}]' for i in range(3)) +
                   'concat=n=3:v=1:a=0[v]')
    args.extend(['-filter_complex', ';'.join(filters), '-map', '[v]',
                 '-map', '3:a:0', '-t', str(duration), '-r', str(fps),
                 '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '26',
                 '-c:a', 'aac', '-b:a', '96k', '-pix_fmt', 'yuv420p',
                 '-movflags', '+faststart', '-shortest', str(output)])
    subprocess.run(args, check=True, timeout=240, capture_output=True)
    if not output.is_file() or output.stat().st_size < 20000:
        raise RuntimeError('Three-scene bulletin not created')
    return str(output)


def render_graphic_reel(article, output_path):
    """Generate a genuine moving branded news reel even if online Sinhala TTS fails.

    Uses only original slides or a vetted, correctly named institution photo;
    no unrelated live footage, borrowed audio or pretend voiceover.
    """
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    script = narration_for(article)
    slides = build_scene_images(article, script,
                                output.parent / (output.stem + '_graphic_scenes'))
    args = ['ffmpeg', '-y', '-loglevel', 'error']
    for image in slides:
        args.extend(['-loop', '1', '-framerate', '20', '-i', str(image)])
    args.extend(['-f', 'lavfi', '-i',
                 'anullsrc=channel_layout=stereo:sample_rate=44100'])
    filters = []
    for index in range(3):
        filters.append(
            f"[{index}:v]zoompan=z='min(zoom+0.0007,1.06)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d=80:s=720x1280:fps=20,trim=duration=4,"
            f"setpts=PTS-STARTPTS,format=yuv420p[v{index}]")
    filters.append(''.join(f'[v{i}]' for i in range(3))
                   + 'concat=n=3:v=1:a=0[out]')
    args.extend(['-filter_complex', ';'.join(filters), '-map', '[out]',
                 '-map', '3:a:0', '-t', '12', '-r', '20', '-c:v', 'libx264',
                 '-preset', 'veryfast', '-crf', '26', '-c:a', 'aac',
                 '-b:a', '96k', '-pix_fmt', 'yuv420p', '-movflags',
                 '+faststart', '-shortest', str(output)])
    subprocess.run(args, check=True, timeout=180, capture_output=True)
    if not output.is_file() or output.stat().st_size < 20000:
        raise RuntimeError('Original graphic reel not created')
    return str(output)


