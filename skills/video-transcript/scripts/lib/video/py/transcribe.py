#!/usr/bin/env python3
"""Transcribe a whole audio file with mlx-whisper into timed segments.

    transcribe.py MODEL AUDIO LANG [INITIAL_PROMPT]
LANG is zh, en, … or auto. Prints one JSON object: {"language": …, "text": …, "segments": [{"start", "end", "text"}, …]}.
Runs offline (HF_HUB_OFFLINE=1 is set by the caller); the model must already be in the Hugging Face cache.
"""
import json, sys
import os

def main():
    model, audio, lang = sys.argv[1], sys.argv[2], sys.argv[3]
    prompt = sys.argv[4] if len(sys.argv) > 4 and sys.argv[4] else None
    if os.environ.get('LALA_ASR_BACKEND') == 'faster':
        from faster_whisper import WhisperModel
        chunks,info=WhisperModel(model,device='cpu',compute_type='int8',local_files_only=True).transcribe(audio,language=None if lang=='auto' else lang,initial_prompt=prompt)
        segs=[dict(start=round(s.start,3),end=round(s.end,3),text=s.text.strip()) for s in chunks if s.text.strip()]
        print(json.dumps(dict(language=info.language,text=''.join(s['text'] for s in segs),segments=segs),ensure_ascii=False))
        return
    import mlx_whisper
    kw = dict(path_or_hf_repo=model, verbose=False, word_timestamps=False, initial_prompt=prompt)
    if lang and lang != 'auto':
        kw['language'] = lang
    r = mlx_whisper.transcribe(audio, **kw)
    segs = [{'start': round(float(s['start']), 2), 'end': round(float(s['end']), 2), 'text': s['text'].strip()} for s in r.get('segments', []) if s.get('text', '').strip()]
    print(json.dumps({'language': r.get('language'), 'text': r.get('text', ''), 'segments': segs}, ensure_ascii=False), flush=True)

if __name__ == '__main__':
    main()
