#!/usr/bin/env python3
"""Add the Apocrypha tracks in AUDIO_DIR/apokrifoj/index.json to the site's audio-index.json.

The existing tracks (La Aŭdebla Biblio) are kept exactly as they are. Earlier
Apocrypha tracks are replaced by the current ones, so running this again after
uploading more verses is safe. A copy of the previous index is kept beside it
(audio-index.json.bak). Only tracks whose MP3 is on disk are added.

    sudo python3 merge_apocrypha_audio.py --audio-dir /srv/biblio/audio --index /var/www/biblio/audio-index.json
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import tempfile

FOLDER = 'apokrifoj'
BOOKS = {'1ES', '4ES', 'TOB', 'JDT', 'ESG', 'WIS', 'SIR', 'BAR', 'PRA', 'SUS', 'BEL', 'PRM', '1MA', '2MA'}
NAME = re.compile(r'^audio/' + FOLDER + r'/\d{2}-[0-9A-Z]{3}-\d{3}-\d{3}\.mp3$')


def apocrypha_tracks(audio_dir):
    """The valid tracks of apokrifoj/index.json whose files exist."""
    path = audio_dir / FOLDER / 'index.json'
    if not path.is_file():
        return []
    tracks = []
    for t in json.loads(path.read_text(encoding='utf-8')).get('tracks', []):
        if (isinstance(t, dict) and isinstance(t.get('src'), str) and NAME.match(t['src'])
                and isinstance(t.get('k'), str) and t['k'].split(' ')[0] in BOOKS
                and isinstance(t.get('start'), int) and isinstance(t.get('end'), int) and 1 <= t['start'] <= t['end']
                and (audio_dir / t['src'][len('audio/'):]).is_file()):
            tracks.append(t)
    return tracks


def merge(existing, extra):
    """existing manifest (dict or list) + extra tracks -> new manifest dict."""
    old = existing.get('tracks', []) if isinstance(existing, dict) else existing or []
    kept = [t for t in old if not (isinstance(t, dict) and t.get('k', '').split(' ')[0] in BOOKS)
            and not (isinstance(t, str) and t.startswith(f'audio/{FOLDER}/'))]
    out = dict(existing) if isinstance(existing, dict) else {'version': 1}
    out['tracks'] = kept + extra
    return out, len(kept)


def write_json(path, data):
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')
    temp.chmod(0o644)
    temp.replace(path)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--audio-dir', type=Path, default=Path('/srv/biblio/audio'))
    p.add_argument('--index', type=Path, default=Path('/var/www/biblio/audio-index.json'))
    args = p.parse_args()
    extra = apocrypha_tracks(args.audio_dir)
    if not extra:
        p.error(f'No Apocrypha MP3s listed in {args.audio_dir / FOLDER / "index.json"}; index left unchanged')
    existing = json.loads(args.index.read_text(encoding='utf-8')) if args.index.is_file() else {'version': 1}
    data, kept = merge(existing, extra)
    if args.index.is_file():
        shutil.copy2(args.index, args.index.with_name(args.index.name + '.bak'))
    write_json(args.index, data)
    print(f'{args.index}: kept {kept} existing tracks, added {len(extra)} Apocrypha verses')


if __name__ == '__main__':
    main()
