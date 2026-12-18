#!/usr/bin/env python3
"""Offline, single-passage Vosk timestamp pilot. Never modifies the source audio."""
import argparse, difflib, json, re, subprocess, unicodedata
from pathlib import Path
from audio_index import chapters, parse

MODEL_URL='https://alphacephei.com/vosk/models/vosk-model-small-eo-0.42.zip'

def words(s):
    return re.findall(r"[^\W_]+(?:'[^\W_]+)*",unicodedata.normalize('NFC',s).casefold().replace('’',"'"))

def align(expected, recognized):
    flat=[]; bounds=[]
    for ref,text in expected:
        start=len(flat);flat.extend(words(text));bounds.append((ref,start,len(flat)))
    heard=[w['word'] for w in recognized]
    matched={}
    for a,b,n in difflib.SequenceMatcher(None,flat,heard,autojunk=False).get_matching_blocks():
        for i in range(n):matched[a+i]=b+i
    # Require the words on each side of the verse boundary to be consecutive
    # matches in the speech result, with high confidence; do not guess cuts.
    cuts=[]
    for ref,start,end in bounds:
        count=end-start
        coverage=sum(i in matched for i in range(start,end))/max(1,count)
        first=matched.get(start);last=matched.get(end-1)
        start_ok=first is not None and (start==0 or matched.get(start-1)==first-1)
        end_ok=last is not None and (end==len(flat) or matched.get(end)==last+1)
        confidence=min((recognized[matched[i]].get('conf',0) for i in (start,end-1) if i in matched),default=0)
        valid=count>0 and coverage>=.85 and start_ok and end_ok and confidence>=.8
        cuts.append(dict(ref=ref,matched_fraction=round(coverage,3),boundary_confidence=confidence,
          start=recognized[first]['start'] if valid else None,
          end=recognized[last]['end'] if valid else None,
          status='candidate_listen_required' if valid else 'needs_manual_review'))
    return cuts

def recognize(path,model_dir):
    from vosk import Model, KaldiRecognizer, SetLogLevel
    SetLogLevel(-1); model=Model(str(model_dir));r=KaldiRecognizer(model,16000);r.SetWords(True)
    cmd=['ffmpeg','-nostdin','-loglevel','error','-i',str(path),'-ac','1','-ar','16000','-f','s16le','pipe:1']
    result=[]
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as p:
        while chunk:=p.stdout.read(8000):
            if r.AcceptWaveform(chunk):result.extend(json.loads(r.Result()).get('result',[]))
        result.extend(json.loads(r.FinalResult()).get('result',[]))
        if p.wait():raise RuntimeError('ffmpeg failed')
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('audio',type=Path,help='One original Esperanto recording with its original filename')
    p.add_argument('--model',type=Path,required=True)
    p.add_argument('--text',type=Path,default=Path(__file__).resolve().parent/'inputs/epo_vpl.txt')
    p.add_argument('--output',type=Path,default=Path('esperanto-alignment-pilot.json'))
    args=p.parse_args()
    b,g=chapters(args.text)
    parsed=parse(args.audio.name,b,g)
    if not parsed:p.error('Filename cannot be mapped safely; choose a normally indexed clip')
    k,s,e=parsed
    corpus={}
    for line in args.text.read_text(encoding='utf-8-sig').splitlines():
        book,cv,txt=line.split(' ',2);corpus[book+' '+cv]=txt
    expected=[(f'{k}:{n}',corpus[f'{k}:{n}']) for n in range(s,e+1)]
    heard=recognize(args.audio,args.model)
    results=align(expected,heard)
    args.output.write_text(json.dumps(dict(audio=args.audio.name,model=MODEL_URL,verses=results,recognized=heard),ensure_ascii=False,indent=2)+'\n')
    print(f'{len(results)} verses; {sum(v["start"] is not None for v in results)} timestamp candidates; all require listening review.')
    print('No audio was cut or changed.')
if __name__=='__main__':main()
