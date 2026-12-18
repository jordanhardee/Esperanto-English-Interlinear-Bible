#!/usr/bin/env python3
"""Audit and encode the Park/Williams verse corpus locally; never download audio."""
import argparse, collections, hashlib, json, math, re, shutil, subprocess, tempfile, unicodedata, zipfile
from pathlib import Path
from historical_web import BOOKS, parse, SHA
from web_layer import MOVED

DATASET = 'https://www.kaggle.com/datasets/bryanpark/the-world-english-bible-speech-dataset'
LICENSE = 'https://creativecommons.org/licenses/by-nc-sa/4.0/'
TRANSCRIPT_SHA = '8af8fbcab104fd8bbc64fc053350dba3025b6fc595f58def5fe88fa7f6e536db'
FOLDERS = 'Genesis Exodus Leviticus Numbers Deuteronomy Joshua Judges Ruth Samuel(1) Samuel(2) Kings(1) Kings(2) Chronicles(1) Chronicles(2) Ezra Nehemiah Esther Job Psalms Proverbs Ecclesiastes Song_of_Solomon Isaiah Jeremiah Lamentations Ezekiel Daniel Hosea Joel Amos Obadiah Jonah Micah Nahum Habakkuk Zephaniah Haggai Zechariah Malachi Matthew Mark Luke John Acts Romans Corinthians(1) Corinthians(2) Galatians Ephesians Philippians Colossians Thessalonians(1) Thessalonians(2) Timothy(1) Timothy(2) Titus Philemon Hebrews James Peter(1) Peter(2) John(1) John(2) John(3) Jude Revelation'.split()
CODES = dict(zip(FOLDERS, BOOKS))
PREFIX = {'Psalms':'Psalm','Proverbs':'Prov','Matthew':'Matt','Peter(2)':'Peter(2)_'}

def normalize(s):
    return re.findall(r"[^\W_]+(?:'[^\W_]+)*", unicodedata.normalize('NFKC',s).casefold().replace('’',"'"))

def transcript(path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.rsplit('/',1)[-1]=='transcript.txt']
            if len(names)!=1: raise ValueError('Expected exactly one transcript.txt')
            raw = z.read(names[0])
    else: raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=TRANSCRIPT_SHA:
        raise ValueError('Transcript differs from reviewed dataset version')
    rows = collections.defaultdict(list)
    for line in raw.decode('utf-8-sig').splitlines():
        p,t,d=line.split('\t')
        folder,stem=p.split('/')
        m=re.fullmatch(re.escape(PREFIX.get(folder,folder))+r'_(\d+)-(\d+)',stem)
        if not m or folder not in CODES: raise ValueError(f'Unknown filename {p}')
        duration=float(d)
        if not math.isfinite(duration) or duration<=0: raise ValueError(f'Invalid duration: {p}')
        ref=f'{CODES[folder]} {int(m[1])}:{int(m[2])}'
        rows[ref].append(dict(path=p+'.wav',text=t,duration=duration))
    return rows

def audit(rows):
    source=parse()
    # Reader key uses the Esperanto/ASV references; no silent renumbering of clips.
    target={k:source[MOVED.get(k,k)] for k in source if k not in MOVED.values()}
    eligible={}; issues={}; counts=collections.Counter()
    for ref,w in target.items():
        candidates=rows.get(ref,[])
        if not w: status='blank_historical_text'
        elif not candidates: status='missing'
        elif len(candidates)!=1: status='duplicate'
        elif normalize(candidates[0]['text'])!=normalize(w): status='wording_or_segmentation_difference'
        else:
            eligible[ref]=candidates[0]
            status='transcript_match'
        counts[status]+=1
        if status!='transcript_match':
            issues[ref]={'status':status,'historical':w,'rows':candidates}
    for ref in sorted(set(rows)-set(target)):
        issues[ref]={'status':'unexpected_reference','rows':rows[ref]}
    return eligible, dict(counts), issues

def json_write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def encode(source,out,eligible,bitrate):
    if not shutil.which('ffmpeg'): raise ValueError('Install ffmpeg first (brew install ffmpeg)')
    if out.exists(): raise ValueError('Output must not exist; use a new staging directory')
    estimate=sum(x['duration'] for x in eligible.values())*bitrate*125+len(eligible)*8192
    parent=out.parent.resolve()
    if not parent.is_dir() or shutil.disk_usage(parent).free < estimate+256*1024**2:
        raise ValueError('Insufficient output disk space')
    # Original ZIP can be read a single WAV at a time; no full WAV extraction.
    archive=zipfile.ZipFile(source) if source.is_file() else None
    if archive:
        lookup={}
        for name in archive.namelist():
            parts=name.split('/')
            if len(parts)>=2 and name.lower().endswith('.wav'):
                suffix='/'.join(parts[-2:])
                if suffix in lookup: raise ValueError('Ambiguous archive member: '+suffix)
                lookup[suffix]=name
    else: lookup={}
    missing=[r for r,x in eligible.items() if (x['path'] not in lookup if archive else not (source/x['path']).is_file())]
    if missing:
        if archive: archive.close()
        raise ValueError(f'{len(missing)} WAVs missing; first: {missing[:5]}')
    out.mkdir()
    media=out/'audio-web'; tracks=[]
    try:
        for i,(ref,row) in enumerate(eligible.items(),1):
            book,cv=ref.split(); c,v=cv.split(':')
            dest=media/book/c/(v+'.mp3');dest.parent.mkdir(parents=True,exist_ok=True)
            if archive:
                with archive.open(lookup[row['path']]) as fin:
                    wav=fin.read()
            else: wav=(source/row['path']).read_bytes()
            subprocess.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-f','wav','-i','pipe:0','-map','0:a:0','-ac','1','-ar','24000','-c:a','libmp3lame','-b:a',f'{bitrate}k','-map_metadata','-1',str(dest)],input=wav,check=True)
            if dest.stat().st_size==0: raise ValueError('Empty MP3: '+ref)
            tracks.append(dict(ref=ref,src=dest.relative_to(out).as_posix()))
            if i%500==0: print(f'{i}/{len(eligible)}',flush=True)
        notice=dict(version=1,edition='historical-web',narrator='David Williams',dataset=DATASET,compiler='Kyubyong Park',license=LICENSE,transcript_sha256=TRANSCRIPT_SHA,text_sha256=SHA,encoding=f'MP3 mono {bitrate} kbps',verification='Transcript match only; recording and boundaries not independently verified',tracks=tracks)
        json_write(out/'web-audio-index.json',notice)
        (media/'ATTRIBUTION.txt').write_text(f'David Williams, narration (original recording public domain). Verse segmentation: Kyubyong Park. {DATASET}\nDataset and re-encoded audio: CC BY-NC-SA 4.0 {LICENSE}\nConverted to mono MP3 at {bitrate} kbps; matched to historical WEB transcripts; individual recordings remain unverified.\n')
    finally:
        if archive: archive.close()
    print(f'Encoded {len(tracks)} clips. Staged at {out}; do not publish before sample listening and rights verification.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('transcript',type=Path,help='transcript.txt or transcript.txt.zip')
    p.add_argument('--report',type=Path,default=Path('web-audio-audit.json'))
    p.add_argument('--source',type=Path,help='Original Kaggle ZIP or extracted WAV directory')
    p.add_argument('--output',type=Path,help='New local staging directory; must be absent')
    p.add_argument('--book',choices=BOOKS,help='Restrict encoding to one book')
    p.add_argument('--limit',type=int,help='Limit encoding to N eligible clips for a listening pilot')
    p.add_argument('--bitrate',type=int,choices=[24,32,48],default=32)
    p.add_argument('--accept-gaps',action='store_true',help='Explicitly encode matching clips only; omit discrepancies')
    a=p.parse_args()
    eligible,counts,issues=audit(transcript(a.transcript))
    json_write(a.report,dict(counts=counts,issues=issues,dataset=DATASET,license=LICENSE))
    print(counts)
    if a.source or a.output:
        if not a.source or not a.output: p.error('--source and --output required together')
        if not a.accept_gaps: p.error('Corpus has known gaps; inspect report and use --accept-gaps for a beta')
        if a.book: eligible={k:v for k,v in eligible.items() if k.startswith(a.book+' ')}
        if a.limit is not None:
            if a.limit<=0:p.error('--limit must be positive')
            eligible=dict(list(eligible.items())[:a.limit])
        if not eligible:p.error('No eligible clips')
        encode(a.source,a.output,eligible,a.bitrate)
if __name__=='__main__':main()
