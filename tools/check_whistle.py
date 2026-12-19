# Copyright (c) 2026 Skitzelles - Bird Whistle
# SPDX-License-Identifier: MIT
"""Listening checks without ears: measures what a person would notice."""
import os
import sys
import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import whistle_engine as w


def env10(sig):
    return np.sqrt(np.convolve(sig ** 2, np.ones(441) / 441, "same"))[::441]


def runs(on, min_len):
    k, out = 0, []
    while k < len(on):
        if not on[k]:
            k += 1
            continue
        j = k
        while j < len(on) and on[j]:
            j += 1
        if j - k >= min_len:
            out.append((k, j))
        k = j
    return out


def report(sig, name):
    e = env10(sig)
    on = e > 0.25 * np.percentile(e, 95)
    held = runs(on, 30)
    dips = tot = 0
    wob = []
    for k, j in held:
        r = 20 * np.log10(e[k + 3:j - 3] / np.median(e[k:j]) + 1e-9)
        tot += (j - k) / 100
        dips += np.sum((r[1:] < -6) & (r[:-1] >= -6))
        wob.append(np.std(r))
    # clicks: sudden jumps far above the local sample-to-sample movement
    d = np.abs(np.diff(sig))
    local = np.convolve(d, np.ones(441) / 441, "same") + 1e-6
    clicks = np.sum(d > 8 * local) / (len(sig) / w.SR)
    starts = len(runs(on, 1)) / (len(sig) / w.SR)
    print(f"{name:28s} dips/s {dips / max(tot, 1e-9):.2f} | wobble {np.median(wob):.1f} dB | "
          f"clicks/s {clicks:.2f} | whistle starts/s {starts:.2f}")


if __name__ == "__main__":
    for f in sys.argv[1:]:
        x = w.decode(f).mean(0).astype(float)
        report(x, f.replace("\\", "/").split("/")[-1][:28])
