#!/usr/bin/env python3
"""Read the Esperanto Apocrypha aloud, one MP3 per verse, with Kokoro.

La Aŭdebla Biblio has no Apocrypha, so these verses are synthesized speech:
Kokoro (Apache 2.0) speaking espeak-ng's Esperanto pronunciation of the 2023
translation in data/apocrypha_epo_vpl.txt.gz. Each verse becomes
esperanto-apocrypha-tts/apokrifoj/67-1ES-001-001.mp3 ... and
apokrifoj/index.json lists them in the audio-index.json track format
({"k": "TOB 1", "start": 1, "end": 1, "src": "audio/apokrifoj/..."}), so the
reader plays any verse, passage or chapter like the human recordings.

Uses the same model files as generate_english_audio.py:
    pip install kokoro-onnx imageio-ffmpeg numpy onnxruntime-gpu[cuda,cudnn]
    python generate_esperanto_apocrypha_audio.py --model-dir kokoro

The run can be stopped and started again: finished verses are kept. Use
--only TOB to try one book first. --duty 0.75 rests the GPU a quarter of the
time; --duty 1 runs flat out. On Windows the PC is kept awake while it runs.

On the server, upload apokrifoj/ into /srv/biblio/audio/ and run
merge_apocrypha_audio.py, which adds these tracks to audio-index.json without
touching the existing ones.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
SOURCE = ('apocrypha_epo_vpl.txt.gz', 'be06e096438f530ee57a6ffcefeca077e88e8fb15c309c2a2cdb6f5725e6993b')
# Same order as apocrypha.py; numbered after the 66 books (Revelation is 66).
BOOKS = ['1ES', '4ES', 'TOB', 'JDT', 'ESG', 'WIS', 'SIR', 'BAR', 'PRA', 'SUS', 'BEL', 'PRM', '1MA', '2MA']
VOICE = 'im_nicola'
LEAD = 0.15        # seconds of silence before and after each verse
FOLDER = 'apokrifoj'


def verses(data_dir):
    """[(book, chapter, verse, text)] in source order, checked against the pinned checksum."""
    raw = gzip.decompress((data_dir / SOURCE[0]).read_bytes())
    if hashlib.sha256(raw).hexdigest() != SOURCE[1]:
        raise SystemExit(f'Unexpected {SOURCE[0]} checksum')
    rows = []
    for line in raw.decode('utf-8').splitlines():
        book, num, text = line.split(' ', 2)
        ch, v = map(int, num.split(':'))
        rows.append((book, ch, v, ' '.join(text.split())))
    assert {r[0] for r in rows} == set(BOOKS)
    return rows


def name(book, ch, v):
    return f'{BOOKS.index(book) + 67}-{book}-{ch:03}-{v:03}.mp3'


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


def keep_awake():
    """Stop Windows from sleeping while this process runs (released when it exits)."""
    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)  # CONTINUOUS | SYSTEM_REQUIRED


def encode(samples, rate, path, ffmpeg):
    import numpy as np
    pcm = (np.clip(samples, -1, 1) * 32767).astype('<i2').tobytes()
    tmp = path.with_name(path.stem + '.part.mp3')
    subprocess.run([ffmpeg, '-v', 'error', '-y', '-f', 's16le', '-ar', str(rate), '-ac', '1', '-i', '-',
                    '-codec:a', 'libmp3lame', '-b:a', '48k', str(tmp)], input=pcm, check=True)
    tmp.replace(path)


def write_index(out, rows, voice):
    """apokrifoj/index.json: a track for every verse whose MP3 is finished."""
    folder = out / FOLDER
    tracks = [dict(k=f'{b} {c}', start=v, end=v, src=f'audio/{FOLDER}/{name(b, c, v)}', synthetic=True)
              for b, c, v, _ in rows if (folder / name(b, c, v)).is_file()]
    index = dict(version=1, source=f'Kokoro text-to-speech (voice {voice}, espeak-ng Esperanto pronunciation) '
                                   'reading the 2023 Esperanto Apocrypha', tracks=tracks)
    tmp = folder / 'index.json.part'
    tmp.write_text(json.dumps(index, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    tmp.replace(folder / 'index.json')
    return len(tracks)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model-dir', type=Path, default=HERE / 'kokoro')
    ap.add_argument('--data-dir', type=Path, default=HERE / 'data')
    ap.add_argument('--out', type=Path, default=HERE / 'esperanto-apocrypha-tts')
    ap.add_argument('--voice', default=VOICE)
    ap.add_argument('--speed', type=float, default=0.95)
    ap.add_argument('--duty', type=float, default=0.75,
                    help='share of the time the GPU works (rests the rest), 0.1 to 1; default 0.75')
    ap.add_argument('--only', help='comma-separated book codes, e.g. TOB,SUS')
    args = ap.parse_args()
    duty = min(1.0, max(0.1, args.duty))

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
    rows = verses(args.data_dir)
    keep_awake()
    sess, provider = session(model)
    kokoro = Kokoro.from_session(sess, str(voices_file))

    only = set(args.only.upper().split(',')) if args.only else None
    folder = args.out / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    todo = [r for r in rows if (not only or r[0] in only) and not (folder / name(*r[:3])).is_file()]
    print(f'{len(todo)} verses to read ({len(rows)} in all), voice {args.voice}, on {provider}, '
          f'GPU duty {duty:.0%}', flush=True)

    started, last_index = time.time(), time.time()
    for n, (book, ch, v, text) in enumerate(todo, 1):
        t0 = time.time()
        samples, rate = kokoro.create(text, voice=args.voice, speed=args.speed, lang='eo')
        pad = np.zeros(int(LEAD * rate), np.float32)
        encode(np.concatenate([pad, samples.astype(np.float32), pad]), rate, folder / name(book, ch, v), ffmpeg)
        if duty < 1:
            time.sleep((time.time() - t0) * (1 / duty - 1))
        if time.time() - last_index > 60 or n == len(todo):
            write_index(args.out, rows, args.voice)
            last_index = time.time()
        if n % 25 == 0 or n == len(todo):
            mins = (time.time() - started) / 60
            left = mins / n * (len(todo) - n)
            print(f'[{n}/{len(todo)}] {book} {ch}:{v}  {mins:.0f} min so far, about {left:.0f} min left', flush=True)
    count = write_index(args.out, rows, args.voice)
    print(f'Done: {count}/{len(rows)} verses. Upload the folder {folder} and run merge_apocrypha_audio.py on the server.')


if __name__ == '__main__':
    sys.exit(main())
