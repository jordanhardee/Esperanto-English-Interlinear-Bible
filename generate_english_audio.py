#!/usr/bin/env python3
"""Read the WEBP text shown on the site aloud, verse by verse, with Kokoro.

Each chapter becomes one MP3 (english-audio/01_GEN_001.mp3 ...) and
english-audio-index.json records where every verse starts and ends, so the
reader can play any verse, passage or chapter, alone or alternating with the
Esperanto recordings. "LORD" and "GOD" are read as "Lord" and "God".

Kokoro (Apache 2.0) model files, from the kokoro-onnx releases:
  https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
  https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin

    pip install kokoro-onnx imageio-ffmpeg numpy
    python generate_english_audio.py --model-dir PATH/TO/MODEL/FILES

The run can be stopped and started again: finished chapters are kept.
Use --only GEN,JUD to try a few books first.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time

from english_audio_index import verses

HERE = Path(__file__).resolve().parent
GAP = 0.6          # seconds of silence between verses
LEAD = 0.3         # silence before the first verse
VOICE = 'bm_george'


def spoken(text):
    """The verse as it should be read: small capitals as ordinary words."""
    text = re.sub(r'\bLORD\b', 'Lord', text)
    text = re.sub(r'\bGOD\b', 'God', text)
    return ' '.join(text.split())


def session(model):
    """An ONNX session on the GPU when one is usable, otherwise the CPU."""
    import onnxruntime as rt
    if hasattr(rt, 'preload_dlls'):
        try:
            rt.preload_dlls()
        except Exception:
            pass
    available = rt.get_available_providers()
    for providers in (['CUDAExecutionProvider', 'CPUExecutionProvider'], ['CPUExecutionProvider']):
        if providers[0] not in available:
            continue
        try:
            s = rt.InferenceSession(str(model), providers=providers)
            return s, s.get_providers()[0]
        except Exception as e:
            print(f'{providers[0]} unavailable ({e}); trying the next option', flush=True)
    raise SystemExit('No usable ONNX Runtime provider')


def encode(samples, rate, path, ffmpeg):
    import numpy as np
    pcm = (np.clip(samples, -1, 1) * 32767).astype('<i2').tobytes()
    tmp = path.with_suffix('.part.mp3')
    subprocess.run([ffmpeg, '-v', 'error', '-y', '-f', 's16le', '-ar', str(rate), '-ac', '1', '-i', '-',
                    '-codec:a', 'libmp3lame', '-b:a', '40k', str(tmp)], input=pcm, check=True)
    tmp.replace(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model-dir', type=Path, default=HERE / 'kokoro')
    ap.add_argument('--out', type=Path, default=HERE / 'english-audio-tts')
    ap.add_argument('--voice', default=VOICE)
    ap.add_argument('--speed', type=float, default=1.0)
    ap.add_argument('--only', help='comma-separated book codes, e.g. GEN,JUD')
    args = ap.parse_args()

    import numpy as np
    from kokoro_onnx import Kokoro
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        ffmpeg = 'ffmpeg'
    model = args.model_dir / 'kokoro-v1.0.onnx'
    voices_file = args.model_dir / 'voices-v1.0.bin'
    if not model.exists() or not voices_file.exists():
        raise SystemExit(f'Put kokoro-v1.0.onnx and voices-v1.0.bin in {args.model_dir}')
    sess, provider = session(model)
    kokoro = Kokoro.from_session(sess, str(voices_file))
    lang = 'en-gb' if args.voice.startswith('b') else 'en-us'

    books, chapters = verses()
    only = set(args.only.upper().split(',')) if args.only else None
    audio_dir = args.out / 'english-audio'
    audio_dir.mkdir(parents=True, exist_ok=True)
    index_path = args.out / 'english-audio-index.json'
    index = json.loads(index_path.read_text(encoding='utf-8')) if index_path.exists() else {}
    index['source'] = f'Kokoro text-to-speech (voice {args.voice}) reading the World English Bible (WEBP)'
    index.setdefault('chapters', {})
    keys = [k for k in chapters if not only or k.split()[0] in only]
    print(f'{len(keys)} chapters, voice {args.voice}, on {provider}', flush=True)

    started = time.time()
    for n, key in enumerate(keys, 1):
        book, ch = key.split()
        name = f'{books.index(book) + 1:02}_{book}_{int(ch):03}.mp3'
        path = audio_dir / name
        if path.exists() and key in index['chapters']:
            continue
        parts, times, at, rate = [], [], LEAD, 24000
        for text in chapters[key]:
            words = spoken(text)
            if not words:
                times.append(None)
                continue
            samples, rate = kokoro.create(words, voice=args.voice, speed=args.speed, lang=lang)
            if parts:
                parts.append(np.zeros(int(GAP * rate), np.float32))
                at += GAP
            parts.append(samples.astype(np.float32))
            times.append([at, at + len(samples) / rate])
            at += len(samples) / rate
        lead = np.zeros(int(LEAD * rate), np.float32)
        tail = np.zeros(int(GAP * rate), np.float32)
        encode(np.concatenate([lead, *parts, tail]), rate, path, ffmpeg)
        # Verse boundaries sit in the middle of the pauses between verses.
        spans = [t for t in times if t]
        for i, t in enumerate(spans):
            t[0] = max(0.0, t[0] - (LEAD if i == 0 else GAP / 2))
            t[1] = t[1] + GAP / 2
        index['chapters'][key] = {'src': 'english-audio/' + name,
                                  't': [[round(a, 2), round(b, 2)] if t else None
                                        for t in times for a, b in [t or (0, 0)]]}
        index_path.write_text(json.dumps(index, separators=(',', ':')), encoding='utf-8')
        mins = (time.time() - started) / 60
        print(f'[{n}/{len(keys)}] {key} {at:.0f}s of audio, {mins:.1f} min so far', flush=True)
    print(f'Done. Upload the folder {args.out} (english-audio/ and english-audio-index.json).')


if __name__ == '__main__':
    sys.exit(main())
