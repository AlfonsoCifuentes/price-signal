#!/usr/bin/env python3
"""Use the author's own recorded narration instead of the ElevenLabs takes.

    python tools/own_voice.py words.json

words.json: {"PRICING_CORTO_01.wav": [[word, start, end], ...], ...} (faster-whisper word timestamps).
CORTO_nn -> vertical_es scene nn, LARGO_nn -> horizontal_es scene nn. For each scene it writes the take and a
character alignment at the paths build_timeline_v3.py expects. Script words are matched to the transcribed words
(difflib); unmatched stretches (numbers said in words, etc.) are spread over the gap by character count.
"""
from pathlib import Path
import difflib, json, re, shutil, subprocess, sys, unicodedata
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import narrate  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
MAP = {'vertical_es': 'CORTO', 'horizontal_es': 'LARGO'}


def norm(w):
    w = unicodedata.normalize('NFD', w.lower())
    return re.sub(r'[^a-z0-9]', '', ''.join(c for c in w if unicodedata.category(c) != 'Mn'))


def align_words(spoken, ws):
    S = spoken.split()
    a, b = [norm(x) for x in S], [norm(w[0]) for w in ws]
    times = [None] * len(S)
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            times[blk.a + k] = (ws[blk.b + k][1], ws[blk.b + k][2])
    # fill gaps by char count between neighbouring anchors
    i = 0
    while i < len(S):
        if times[i] is None:
            j = i
            while j < len(S) and times[j] is None:
                j += 1
            t0 = times[i - 1][1] if i else 0.0
            t1 = times[j][0] if j < len(S) else ws[-1][2]
            t1 = max(t1, t0 + 0.05 * (j - i))
            tot = sum(len(S[k]) for k in range(i, j)) or 1
            c = t0
            for k in range(i, j):
                d = (t1 - t0) * len(S[k]) / tot
                times[k] = (c, c + d)
                c += d
            i = j
        else:
            i += 1
    return S, times


def snap_to_onsets(times, words_, wav, lead=0.02, win=0.35, quiet=0.06, hop=0.005):
    """Word starts that follow a pause snap to the real voice onset measured on the waveform (whisper timestamps drift
    by up to ~150 ms there); word ends before a pause snap to the real offset. Words inside a phrase keep their time."""
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(wav), '-f', 'f32le', '-ac', '1', '-ar', '16000', '-'], capture_output=True)
    a = np.frombuffer(r.stdout, dtype=np.float32); h = int(16000 * hop); n = len(a) // h
    db = 20 * np.log10(np.sqrt((a[:n * h].reshape(n, h) ** 2).mean(1)) + 1e-9)
    sp = db > max(np.percentile(db, 10) + 14, -48)
    q = int(quiet / hop)
    ons = [i * hop for i in range(q, n) if sp[i] and not sp[i - q:i].any()]
    offs = [i * hop for i in range(1, n - q) if sp[i - 1] and not sp[i:i + q].any()]
    out = [list(t) for t in times]
    for o in ons:
        prev = [x for x in offs if x < o]
        s0 = (prev[-1] if prev else 0.0) - 0.25  # the pause this onset ends: the first word after it owns the onset
        cand = [k for k in range(len(times)) if s0 <= times[k][0] <= o + win and times[k][0] >= o - win]
        if cand:
            out[cand[0]][0] = o - lead
    for o in offs:
        k = min(range(len(times)), key=lambda j: abs(times[j][1] - o))
        if abs(times[k][1] - o) <= win:
            out[k][1] = o
    for k in range(1, len(out)):  # keep order; a word never gets less room than ~45 ms per letter
        need = out[k - 1][0] + max(0.05, min(0.045 * len(words_[k - 1]), 0.3))
        if out[k][0] < need:
            out[k][0] = need
    for k in range(len(out)):
        out[k][1] = max(out[k][1], out[k][0] + 0.04)
        if k + 1 < len(out) and out[k][1] > out[k + 1][0]:
            out[k][1] = out[k + 1][0]
    return [tuple(x) for x in out]


def main(words_json):
    words = json.loads(Path(words_json).read_text(encoding='utf-8'))
    for video, tag in MAP.items():
        for n, job in enumerate(narrate.plan(video), 1):
            src = HERE / 'audios' / f'PRICING_{tag}_{n:02d}.wav'
            S, times = align_words(job['text'], words[src.name])
            times = snap_to_onsets(times, S, src)
            chars, st, en = [], [], []
            for wi, (w, (a, b)) in enumerate(zip(S, times)):
                if wi:
                    chars.append(' '); st.append(times[wi - 1][1]); en.append(a)
                for ci, ch in enumerate(w):
                    chars.append(ch)
                    st.append(a + (b - a) * ci / len(w)); en.append(a + (b - a) * (ci + 1) / len(w))
            assert ''.join(chars) == job['text']
            shutil.copyfile(src, job['mp3'])  # WAV bytes under the take's name: ffmpeg probes by content
            job['align'].write_text(json.dumps({'text': job['text'], 'alignment': {
                'characters': chars, 'character_start_times_seconds': st, 'character_end_times_seconds': en}}), encoding='utf-8')
            miss = sum(1 for x in zip(S, times) if False)
            print(video, job['scene'], src.name, f'{len(S)} words')


if __name__ == '__main__':
    main(sys.argv[1])
