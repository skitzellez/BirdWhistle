# Copyright (c) 2026 Skitzelles - Bird Whistle
# SPDX-License-Identifier: MIT
"""Turn any song into a clean whistle a bird can learn.

Steps: decode any audio file -> pull the singing voice out of the mix (Demucs)
-> follow its melody (CREPE pitch tracker) -> tidy it into clear notes ->
play that melody back as a synthetic human-style whistle.
"""
import os
import numpy as np
import av
import torch
import soundfile as sf

SR = 44100

# Centre pitch per bird (Hz), kept inside normal human lip-whistle range (~600-2000 Hz). The melody is moved by whole
# octaves so it keeps its tune but sits where the bird whistles best.
BIRDS = {
    "Cockatiel": 1000.0,
    "Budgie / Parakeet": 1300.0,
    "Conure / Small parrot": 1100.0,
    "African Grey / Amazon": 900.0,
    "Starling / Songbird": 1600.0,
    "Keep the song's own pitch": None,
}


def decode(path, sr=SR):
    """Any format PyAV/FFmpeg knows (mp3, m4a, flac, ogg, wav, video files...) -> float32 stereo [2, n]."""
    chunks = []
    with av.open(path) as f:
        stream = next(s for s in f.streams if s.type == "audio")
        res = av.AudioResampler(format="fltp", layout="stereo", rate=sr)
        for frame in f.decode(stream):
            for out in res.resample(frame):
                chunks.append(out.to_ndarray())
        for out in res.resample(None):
            chunks.append(out.to_ndarray())
    if not chunks:
        raise ValueError("No sound found in this file.")
    return np.concatenate(chunks, axis=1).astype(np.float32)


_model = None


def separate_melody(audio, progress):
    """Return mono (vocals, lead instruments) tracks pulled out of the mix."""
    global _model
    from demucs.pretrained import get_model
    from demucs.apply import apply_model
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    if _model is None:
        progress(0.08, "Loading the music splitter (first time downloads it)...")
        _model = get_model("htdemucs")
        _model.eval()
    _model.to(dev)
    progress(0.12, "Pulling the melody out of the music...")
    wav = torch.from_numpy(audio)
    if _model.samplerate != SR:
        raise RuntimeError("unexpected model rate")
    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-8
    with torch.no_grad():
        stems = apply_model(_model, ((wav - mean) / std)[None], device=dev,
                            split=True, overlap=0.25, progress=False)[0]
    stems = stems * std + mean
    names = _model.sources
    vocals = stems[names.index("vocals")].mean(0).numpy()
    other = stems[names.index("other")].mean(0).numpy()
    return vocals, other


def track_pitch(mono, threshold=0.3):
    """Pitch (Hz, 0 = silent) and loudness every 10 ms."""
    import torchcrepe
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    x = torch.from_numpy(mono)[None]
    import torchaudio.functional as F
    x16 = F.resample(x, SR, 16000)
    hop = 160  # 10 ms at 16 kHz
    f0, per = torchcrepe.predict(x16, 16000, hop, 65.0, 1400.0, "full",
                                 batch_size=1024, device=dev, return_periodicity=True)
    per = torchcrepe.filter.median(per, 3)
    f0 = torchcrepe.filter.mean(f0, 3)
    f0 = f0[0].cpu().numpy()
    per = per[0].cpu().numpy()
    # Loudness per frame from the separated track
    hop44 = SR // 100
    n = len(f0)
    pad = np.pad(mono, (0, max(0, n * hop44 - len(mono))))[: n * hop44]
    loud = np.sqrt(np.mean(pad.reshape(n, hop44) ** 2, axis=1))
    voiced = (per > threshold) & (loud > 0.08 * np.percentile(loud, 95))
    f0[~voiced] = 0.0
    return f0, loud


VOICE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voices")
DEFAULT_VOICE = [os.path.join(VOICE_DIR, "default.ogg"), os.path.join(VOICE_DIR, "tune2.ogg")]


def _bandlimit(z, bw, sr=SR):
    spec = np.fft.fft(z)
    fr = np.fft.fftfreq(len(z), 1 / sr)
    spec *= np.exp(-0.5 * (fr / bw) ** 2)
    return np.fft.ifft(spec)


_voice_cache = {}


def analyse_voice(paths):
    """Several recordings -> one pool of real whistle texture (see _analyse_one)."""
    if isinstance(paths, str):
        paths = [paths]
    key = tuple(paths)
    if key in _voice_cache:
        return _voice_cache[key]
    texs, regions, off = [], [], 0
    for p in paths:
        t, r = _analyse_one(p)
        texs.append(t)
        regions += [(a + off, b + off) for a, b in r]
        off += len(t)
    _voice_cache[key] = (np.concatenate(texs), regions)
    return _voice_cache[key]


def _analyse_one(path):
    """Take a real whistle recording apart into its 'texture': the breath, flutter,
    loudness and attacks of a human whistle, with the melody removed.

    Returns (texture, regions): texture is a complex signal at 0 Hz that can be
    put back onto any pitch; regions are the (start, end) samples where the
    person was actually whistling.
    """
    a = decode(path).mean(0).astype(np.float64)
    hop, H = 220, 2048
    win = np.hanning(H)
    lo, hi = int(300 * H / SR), int(4000 * H / SR)
    starts = np.arange(0, max(1, len(a) - H), hop)
    fr = np.zeros(len(starts))
    amp = np.zeros(len(starts))
    for i, s in enumerate(starts):
        S = np.abs(np.fft.rfft(a[s:s + H] * win))
        j = lo + int(np.argmax(S[lo:hi]))
        y0, y1, y2 = np.log(S[j - 1] + 1e-12), np.log(S[j] + 1e-12), np.log(S[j + 1] + 1e-12)
        d = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2 + 1e-12)
        fr[i] = (j + d) * SR / H
        amp[i] = S[j]
    on = amp > 0.04 * np.percentile(amp, 95)
    # join notes split by gaps under 50 ms
    k = 0
    while k < len(on):
        if on[k]:
            k += 1
            continue
        j = k
        while j < len(on) and not on[j]:
            j += 1
        if k > 0 and j < len(on) and (j - k) * hop < 0.05 * SR:
            on[k:j] = True
        k = j
    if on.sum() < 10:
        raise ValueError("No clear whistle found in that recording.")
    fr[~on] = np.interp(np.flatnonzero(~on), np.flatnonzero(on), fr[on])
    fr = np.convolve(np.pad(fr, 3, mode="edge"), np.ones(7) / 7, "valid")
    centers = starts + H // 2
    f_s = np.interp(np.arange(len(a)), centers, fr)
    phi = 2 * np.pi * np.cumsum(f_s) / SR
    # analytic signal of the whistle band only
    X = np.fft.fft(a)
    f_all = np.fft.fftfreq(len(a), 1 / SR)
    X[(f_all < 300) | (f_all > 4000)] = 0
    X[f_all > 0] *= 2
    z = np.fft.ifft(X)
    tex = _bandlimit(z * np.exp(-1j * phi), 350.0)
    on_s = np.interp(np.arange(len(a)), centers, on.astype(float)) > 0.5
    regions = []
    k = 0
    while k < len(on_s):
        if not on_s[k]:
            k += 1
            continue
        j = k
        while j < len(on_s) and on_s[j]:
            j += 1
        if j - k > int(0.12 * SR):
            # keep the fine texture and pitch wobble, drop the note's own swell
            # and fade (stitching swells together made the volume pump)
            mag = np.abs(tex[k:j])
            w = int(0.04 * SR)
            smooth = np.sqrt(np.convolve(mag ** 2, np.hanning(w) / np.hanning(w).sum(), "same"))
            seg = tex[k:j] / (smooth + 1e-3 * smooth.max())
            # Pitch wobble: the real whistle's tiny pitch movements, with sudden
            # jumps (from quiet or noisy moments) smoothed and capped at +-25 Hz.
            dph = np.diff(np.unwrap(np.angle(seg)), prepend=np.angle(seg[0]))
            dev = np.clip(dph * SR / (2 * np.pi), -60, 60)
            g = int(0.008 * SR)
            dev = np.clip(np.convolve(dev, np.hanning(g) / np.hanning(g).sum(), "same"), -25, 25)
            ph = 2 * np.pi * np.cumsum(dev) / SR
            # Loudness: the real flutter, but gentle (no drop-outs)
            m = np.clip(np.abs(seg), 0.6, 1.4)
            m = np.convolve(m, np.hanning(4 * g) / np.hanning(4 * g).sum(), "same")
            m = 1 + 1.2 * (m - 1)
            tex[k:j] = m * np.exp(1j * ph)
            # trim 40 ms each side, where the note was starting/ending
            if j - k > 3 * w:
                regions.append((k + w, j - w))
        k = j
    if not regions:
        raise ValueError("No clear whistle found in that recording.")
    return tex, regions


def _texture_run(tex, regions, L, rng, attack=True):
    """L samples of real whistle texture: starts with a real attack, then joins
    pieces from the recording with 40 ms phase-matched crossfades."""
    xf = int(0.08 * SR)
    out = np.zeros(L, complex)
    pos = 0
    first = attack
    while pos < L:
        need = L - pos
        longer = [r for r in regions if r[1] - r[0] >= min(need, 0.3 * SR)]
        s, e = (longer or regions)[rng.integers(len(longer or regions))]
        body_end = e
        if first:
            a = s
        else:
            a = s + int(rng.integers(0, max(1, body_end - s - 2 * xf)))
        piece = tex[a:max(a + xf * 2, body_end)].copy()
        if pos == 0:
            take = min(len(piece), L)
            out[:take] = piece[:take]
            pos = take
        else:
            # Join in polar form: loudness and pitch-wobble fade separately, so
            # the two pieces can never cancel each other out (that was the
            # "cutting in and out").
            o = pos - xf
            take = min(len(piece), L - o)
            nf = min(xf, take)
            fade = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, nf))
            A, Bp = out[o:o + nf], piece[:nf]
            pa = np.unwrap(np.angle(A))
            pb = np.unwrap(np.angle(Bp))
            pb += pa[nf // 2] - pb[nf // 2]           # line the pieces up mid-join
            mag = (1 - fade) * np.abs(A) + fade * np.abs(Bp)
            ph = (1 - fade) * pa + fade * pb
            rest = piece[nf:take] * np.exp(1j * (pb[-1] - np.angle(Bp[-1])))
            out[o:o + nf] = mag * np.exp(1j * ph)
            out[o + nf:o + take] = rest
            pos = o + take
        first = False
        if len(piece) <= xf:
            break
    return out


def synth_whistle(f0, loud, speed, fps=100, sr=SR, voice=None):
    """Whistle the pitch line with a real person's whistle: the recorded breath,
    flutter and note attacks are laid onto the new melody."""
    tex, regions = analyse_voice(voice or DEFAULT_VOICE)
    rng = np.random.default_rng(3)
    n_frames = len(f0)
    dur = n_frames / fps / speed
    n = int(dur * sr)
    t_frames = np.arange(n_frames) / fps / speed
    t = np.arange(n) / sr
    voiced = f0 > 0
    idx = np.flatnonzero(voiced)
    if len(idx) == 0:
        raise ValueError("Couldn't hear a tune in this song.")
    lf = np.log(np.where(voiced, f0, 1.0))
    lf[~voiced] = np.interp(np.flatnonzero(~voiced), idx, lf[idx])
    k = max(1, int(0.03 * fps))
    lf = np.convolve(np.pad(lf, k, mode="edge"), np.ones(2 * k + 1) / (2 * k + 1), "valid")
    freq = np.exp(np.interp(t, t_frames, lf))
    phase = 2 * np.pi * np.cumsum(freq) / sr
    # real texture for every stretch of whistling
    on = np.interp(t, t_frames, voiced.astype(float)) > 0.5
    B = np.zeros(n, complex)
    edge = np.zeros(n)
    att, rel = int(0.02 * sr), int(0.04 * sr)
    s = 0
    while s < n:
        if not on[s]:
            s += 1
            continue
        e = s
        while e < n and on[e]:
            e += 1
        L = e - s
        B[s:e] = _texture_run(tex, regions, L, rng)
        # fade in and out inside the note, so it reaches silence before it stops
        i = np.arange(L)
        ramp = np.minimum(1.0, np.minimum(i / att, (L - 1 - i) / rel))
        edge[s:e] = 0.5 - 0.5 * np.cos(np.pi * ramp)
        s = e
    # gentle edges + the song's loudness
    lvl = np.interp(t, t_frames, 0.8 + 0.2 * np.clip(loud, 0, 1))
    env = edge * lvl
    out = np.real(B * np.exp(1j * phase)) * env
    out /= np.max(np.abs(out)) + 1e-9
    return (out * 0.8).astype(np.float32)


# Krumhansl-Kessler key profiles (how much each scale step is heard in a key)
_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
NOTE_NAMES = "C C# D D# E F F# G G# A A# B".split()


def to_midi(f):
    return 69 + 12 * np.log2(f / 440.0)


def to_hz(m):
    return 440.0 * 2 ** ((np.asarray(m, float) - 69) / 12)


def segment_notes(f0, min_len=6):
    """Cut a pitch line (Hz per 10 ms, 0 = silent) into notes [start, end, held pitch (midi)].

    A new note starts when the pitch moves more than 3/4 of a semitone and stays
    there for 60 ms. Short pieces (slides into a note) join the note they lead to.
    The note's pitch is the median of its middle part, where the singer holds it.
    """
    f = f0.copy()
    v = f > 0
    # bridge gaps of up to 40 ms (consonants)
    idx = np.flatnonzero(v)
    for a, b in zip(idx[:-1], idx[1:]):
        if 1 < b - a <= 5:
            f[a + 1:b] = np.geomspace(f[a], f[b], b - a + 1)[1:-1]
    v = f > 0
    notes = []
    k = 0
    n = len(f)
    while k < n:
        if not v[k]:
            k += 1
            continue
        j = k
        while j < n and v[j]:
            j += 1
        m = to_midi(f[k:j])
        if len(m) >= 5:
            pad = np.pad(m, 2, mode="edge")
            m = np.median(np.lib.stride_tricks.sliding_window_view(pad, 5), axis=1)
        cuts = [0]
        ref, pend = m[0], None
        for i in range(1, len(m)):
            if abs(m[i] - ref) > 0.75:
                if pend is None:
                    pend = i
                if i - pend + 1 >= 6:
                    cuts.append(pend)
                    ref = np.median(m[pend:i + 1])
                    pend = None
            else:
                pend = None
                ref = np.median(m[max(cuts[-1], i - 25):i + 1])
        cuts.append(len(m))
        segs = list(zip(cuts[:-1], cuts[1:]))
        # short pieces join the following note (or the previous one at a phrase end)
        merged = []
        carry = None
        for si, (a, b) in enumerate(segs):
            if carry is not None:
                a, carry = carry, None
            if b - a < min_len:
                if si < len(segs) - 1:
                    carry = a
                    continue
                if merged:
                    merged[-1][1] = b
                    continue
            merged.append([a, b])
        for a, b in merged:
            if b - a < min_len:
                continue
            mid = m[a + (b - a) // 5: b - (b - a) // 5] if b - a >= 10 else m[a:b]
            notes.append([k + a, k + b, float(np.median(mid))])
        k = j
    return notes


def detect_key(notes):
    """Song key from how long each pitch class sounds (Krumhansl-Schmuckler)."""
    hist = np.zeros(12)
    for a, b, m in notes:
        hist[int(round(m)) % 12] += b - a
    best = (-2, 0, "major")
    for tonic in range(12):
        for prof, mode in ((_MAJOR, "major"), (_MINOR, "minor")):
            r = np.corrcoef(hist, np.roll(prof, tonic))[0, 1]
            if r > best[0]:
                best = (r, tonic, mode)
    _, tonic, mode = best
    steps = [0, 2, 4, 5, 7, 9, 11] if mode == "major" else [0, 2, 3, 5, 7, 8, 10]
    return tonic, mode, {(tonic + s) % 12 for s in steps}


def snap_to_key(m, scale):
    """Nearest semitone; if that note is outside the key and a key note is close, use the key note."""
    r = int(round(m))
    if r % 12 in scale:
        return r
    for c in sorted((r - 1, r + 1), key=lambda c: abs(c - m)):
        if c % 12 in scale and abs(c - m) < 0.65:
            return c
    return r


def instrument_notes(other, gaps_mask, center_midi):
    """Lead line of the band where nobody sings: Basic Pitch transcribes the notes
    and the highest note at each moment is taken as the tune (the 'skyline')."""
    import tempfile
    from basic_pitch.inference import predict
    from basic_pitch import ICASSP_2022_MODEL_PATH
    tmp = os.path.join(tempfile.gettempdir(), "birdwhistle_music.wav")
    sf.write(tmp, other, SR)
    try:
        _, _, events = predict(tmp, ICASSP_2022_MODEL_PATH, onset_threshold=0.5,
                               frame_threshold=0.35, minimum_note_length=90,
                               minimum_frequency=100.0, maximum_frequency=2000.0)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    n = len(gaps_mask)
    top = np.zeros(n)
    for st, en, pitch, amp, _ in events:
        if amp < 0.3:
            continue
        a, b = int(st * 100), min(n, int(en * 100))
        top[a:b] = np.maximum(top[a:b], pitch)
    top[~gaps_mask] = 0
    notes = []
    k = 0
    while k < n:
        if top[k] == 0:
            k += 1
            continue
        j = k
        while j < n and top[j] == top[k]:
            j += 1
        if j - k >= 8:
            notes.append([k, j, float(top[k])])
        k = j
    # move each instrumental passage by whole octaves next to the singer's range
    out = []
    i = 0
    while i < len(notes):
        g = [notes[i]]
        while i + 1 < len(notes) and notes[i + 1][0] - g[-1][1] < 50:
            i += 1
            g.append(notes[i])
        med = np.median([x[2] for x in g])
        shift = 12 * round((center_midi - med) / 12)
        out += [[a, b, m + shift] for a, b, m in g]
        i += 1
    return out


def simplify(notes, min_len=10, join_gap=15):
    """Whistle like a person: notes under 100 ms join their neighbour, and gaps
    under 150 ms are bridged so the tune flows instead of beeping."""
    out = []
    for a, b, m, l in notes:
        if out and b - a < min_len and a - out[-1][1] <= join_gap:
            out[-1][1] = b
            continue
        if b - a < min_len // 2:
            continue
        if out and 0 < a - out[-1][1] <= join_gap:
            out[-1][1] = a
        out.append([a, b, m, l])
    return out


def render_notes(notes, n_frames, f0_raw, snap, scale):
    """Notes -> pitch line + loudness for the whistle synth."""
    f = np.zeros(n_frames)
    lv = np.zeros(n_frames)
    notes = simplify(sorted(notes))
    prev_end, prev_m = -10, None
    for a, b, m, src_loud in notes:
        a, b = int(a), int(min(b, n_frames))
        if snap:
            mm = snap_to_key(m, scale)
            # a repeated note gets a tiny break so the bird hears two notes
            if prev_m == mm and a - prev_end <= 1:
                a += 3
            f[a:b] = to_hz(mm)
            prev_m = mm
        else:
            seg = f0_raw[a:b]
            f[a:b] = np.where(seg > 0, seg, to_hz(m))
        lv[a:b] = src_loud
        prev_end = b
    return f, lv


def convert(path, out_dir, bird="Cockatiel", speed=1.0, clip_seconds=None,
            repeats=1, snap=True, fill_music=True, voice=None, progress=lambda p, m: None):
    progress(0.02, "Opening the song...")
    audio = decode(path)
    if clip_seconds:
        audio = audio[:, : int(clip_seconds * SR)]
    vocals, other = separate_melody(audio, progress)
    progress(0.45, "Following the singer's tune...")
    fv, lv = track_pitch(vocals)
    n = len(fv)
    sung_notes = segment_notes(fv)
    progress(0.6, "Finding the song's key...")
    inst = []
    if len(sung_notes) >= 8:
        tonic, mode, scale = detect_key(sung_notes)
        center = float(np.median([m for _, _, m in sung_notes]))
    else:
        tonic, mode, scale, center = 0, "major", set(range(12)), 72.0
    lvn = lv / (np.percentile(lv[fv > 0], 90) + 1e-9) if (fv > 0).any() else lv
    notes = [[a, b, m, float(np.clip(np.median(lvn[a:b]), 0.3, 1.0))] for a, b, m in sung_notes]
    if fill_music:
        progress(0.68, "Following the music between the singing...")
        sung = np.zeros(n, bool)
        for a, b, _ in sung_notes:
            sung[a:b] = True
        # music counts only where nobody has sung for 0.3 s either side
        gaps = np.convolve(sung.astype(float), np.ones(61), "same") == 0
        inst = instrument_notes(other[: n * (SR // 100)], gaps, center)
        if len(sung_notes) < 8 and inst:
            tonic, mode, scale = detect_key(inst)
            center = float(np.median([m for _, _, m in inst]))
        notes += [[a, b, m, 0.8] for a, b, m in inst]
    if not notes:
        raise ValueError("Couldn't hear a tune in this song.")
    progress(0.82, "Shaping clear whistle notes...")
    f0, loud = render_notes(notes, n, fv, snap, scale)
    target = BIRDS.get(bird)
    if target:
        f0 = f0 * (2.0 ** round(np.log2(target / to_hz(center))))
    source = ("singing + music" if sung_notes and inst else "singing" if sung_notes else "music")
    source += f", key {NOTE_NAMES[tonic]} {mode}"
    progress(0.88, "Whistling it...")
    w = synth_whistle(f0, loud, speed, voice=voice)
    # Keep the song's own timing (whistle lines up with the original); only trim the tail.
    nz = np.where(np.abs(w) > 1e-3)[0]
    w = w[: nz[-1] + SR // 2]
    if repeats > 1:
        gap = np.zeros(int(2.0 * SR), np.float32)
        w = np.concatenate([np.concatenate([w, gap]) for _ in range(repeats)])
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.splitext(os.path.basename(path))[0]
    out = os.path.join(out_dir, f"{base} - whistle.wav")
    sf.write(out, w, SR)
    progress(1.0, "Done")
    return out, source, len(w) / SR
