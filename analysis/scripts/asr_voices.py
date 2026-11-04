"""Transcribe decoded voice clips with faster-whisper (large-v3, Japanese).

Writes {clip_name: {"text", "dur"}} to <out.json>; clips already in the file
are skipped, so the run can be resumed.

usage: asr_voices.py <out.json> <wav_dir>...
"""
import glob, json, os, sys, wave
import onnxruntime
onnxruntime.preload_dlls()
from faster_whisper import WhisperModel


def main():
    out = sys.argv[1]
    res = json.load(open(out, encoding='utf-8')) if os.path.exists(out) else {}
    files = sorted(f for d in sys.argv[2:] for f in glob.glob(os.path.join(d, '*.wav')))
    model = WhisperModel('large-v3', device='cuda', compute_type='float16')
    for i, f in enumerate(files):
        name = os.path.basename(f)[:-4]
        if name in res:
            continue
        with wave.open(f) as w:
            dur = w.getnframes() / w.getframerate()
        segs, _ = model.transcribe(f, language='ja', beam_size=5, vad_filter=False,
                                   condition_on_previous_text=False)
        res[name] = {'text': ''.join(s.text for s in segs).strip(), 'dur': round(dur, 3),
                     'pack': os.path.basename(os.path.dirname(f))}
        if i % 100 == 0:
            json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            print(f'{i}/{len(files)}', flush=True)
    json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('done', len(res))


if __name__ == '__main__':
    main()
