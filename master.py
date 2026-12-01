"""master.py: Hall, Delay und Mastering fuer Device-Clips (ohne Stimme).

Reihenfolge:
 0. Raum: Reverb und Ping-Pong-Delay (Sends, tempo-synchron)
 1. Mono-Bass: unter 120 Hz mono
 2. Stereobreite: Mitte ab 1200 Hz, 11 ms verzoegert, mit 85 % in die Seiten
 3. Parallelkompression: -28 dB, 6:1, 3 ms / 90 ms, +12 dB Makeup, leichte Saettigung, 45 % zum trockenen Signal
 4. EQ: +2,5 dB bei 58 Hz (Q 0,9), High Shelf +2,5 dB ab 9 kHz
 5. Soft-Clip der Spitzen, dann Limiter mit 4x Oversampling, Attack 1 ms, Release 60 ms, Pegel davor auf etwa -11 LUFS
 6. Ceiling: -4 dB fuer AAC-Video, -1 dB fuer WAV
"""
import numpy as np, subprocess, tempfile, os
from scipy import signal
from scipy.ndimage import minimum_filter1d


def lr4(x, f, sr, kind):
    """Linkwitz-Riley 4. Ordnung (zwei Butterworth 2. Ordnung hintereinander)."""
    sos = signal.butter(2, f, kind, fs=sr, output='sos')
    return signal.sosfilt(sos, signal.sosfilt(sos, x, axis=0), axis=0)


def biquad(kind, f, sr, gain_db, q=0.707):
    A = 10 ** (gain_db / 40); w = 2 * np.pi * f / sr; c, s = np.cos(w), np.sin(w); al = s / (2 * q)
    if kind == 'peak':
        b = [1 + al * A, -2 * c, 1 - al * A]; a = [1 + al / A, -2 * c, 1 - al / A]
    else:  # high shelf, Steigung 1
        al = s / 2 * np.sqrt(2); sq = 2 * np.sqrt(A) * al
        b = [A * ((A + 1) + (A - 1) * c + sq), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - sq)]
        a = [(A + 1) - (A - 1) * c + sq, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - sq]
    return np.array(b) / a[0], np.array(a) / a[0]


def space(x, sr, bpm, rev=0.30, dly=0.22, seed=7):
    """Reverb (generierte Raumantwort, 2,2 s) und Ping-Pong-Delay (punktierte Achtel)."""
    n = len(x); out = x.copy()
    send = signal.sosfilt(signal.butter(2, [250, 7000], 'bandpass', fs=sr, output='sos'), x.mean(1))
    if rev > 0:
        rt, L = 2.2, int(2.6 * sr); t = np.arange(L) / sr
        rng = np.random.default_rng(seed)
        ir = rng.standard_normal((L, 2)) * np.exp(-6.9 * t / rt)[:, None]
        ir = signal.sosfilt(signal.butter(1, 5500, 'low', fs=sr, output='sos'), ir, axis=0)
        pre = int(0.025 * sr); ir = np.vstack([np.zeros((pre, 2)), ir])
        ir /= np.sqrt((ir ** 2).sum(0, keepdims=True))
        wet = np.stack([signal.fftconvolve(send, ir[:, c])[:n] for c in range(2)], 1)
        out += rev * wet
    if dly > 0:
        d = int(round(0.75 * 60 / bpm * sr)); fb = 0.42
        tap = signal.sosfilt(signal.butter(2, [300, 4500], 'bandpass', fs=sr, output='sos'), send)
        wet = np.zeros((n, 2))
        for k in range(1, 8):
            o = k * d
            if o >= n: break
            wet[o:, k % 2] += (fb ** (k - 1)) * tap[:n - o]
        out += dly * wet
    return out


def compressor(x, sr, thr=-28.0, ratio=6.0, att=0.003, rel=0.090, makeup=12.0):
    lvl = 20 * np.log10(np.abs(x).max(1) + 1e-9)
    over = np.maximum(0.0, lvl - thr)
    target = -over * (1 - 1 / ratio)
    aa, ar = np.exp(-1 / (att * sr)), np.exp(-1 / (rel * sr))
    g = np.empty_like(target); cur = 0.0
    for i, v in enumerate(target.tolist()):
        cur = (aa if v < cur else ar) * cur + (1 - (aa if v < cur else ar)) * v
        g[i] = cur
    return x * (10 ** ((g + makeup) / 20))[:, None]


def limiter(x, sr, ceil_db, att=0.001, rel=0.060, os_=4, passes=4):
    c = 10 ** (ceil_db / 20)
    up = signal.resample_poly(x, os_, 1, axis=0)
    pk = np.abs(up).max(1)
    tgt = np.minimum(1.0, c / np.maximum(pk, 1e-9))
    blk = tgt[:len(tgt) // os_ * os_].reshape(-1, os_).min(1)          # Huellkurve auf 1x
    A = max(1, int(att * sr))
    blk = minimum_filter1d(blk, size=2 * A + 1, mode='nearest')          # Vorausschau
    ar = np.exp(-1 / (rel * sr)); g = np.empty_like(blk); cur = 1.0
    for i, v in enumerate(blk.tolist()):
        cur = v if v < cur else ar * cur + (1 - ar) * v
        g[i] = cur
    g = np.convolve(g, np.ones(A) / A, 'same')                           # weicher Einsatz
    gu = np.repeat(g, os_)
    gu = np.concatenate([gu, np.full(len(up) - len(gu), gu[-1])])
    y = signal.resample_poly(up * gu[:, None], 1, os_, axis=0)[:len(x)]
    tp = np.abs(signal.resample_poly(y, os_, 1, axis=0)).max()
    if tp > c * 1.001:
        if passes > 1:                     # Restspitzen nach dem Runterrechnen lokal nachregeln
            return limiter(y, sr, ceil_db, att, rel, os_, passes - 1)
        y *= c / tp
    return y


def softclip(x, thr_db, os_=4):
    """Weiches Abrunden der hoechsten Spitzen vor dem Limiter (4x Oversampling)."""
    t = 10 ** (thr_db / 20)
    up = signal.resample_poly(x, os_, 1, axis=0)
    return signal.resample_poly(t * np.tanh(up / t), 1, os_, axis=0)[:len(x)]


def lufs(x, sr):
    with tempfile.NamedTemporaryFile(suffix='.f32', delete=False) as f:
        x.astype(np.float32).tofile(f.name)
    r = subprocess.run(['ffmpeg', '-hide_banner', '-f', 'f32le', '-ar', str(sr), '-ac', '2', '-i', f.name,
                        '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True).stderr
    os.unlink(f.name)
    return float([l for l in r.split('Summary:')[1].splitlines() if ' I:' in l][0].split()[1])


def master(x, sr, bpm=144, rev=0.30, dly=0.22, target=-11.0, ceil_db=-4.0):
    x = signal.sosfilt(signal.butter(2, 25, 'high', fs=sr, output='sos'), x, axis=0)
    x = space(x, sr, bpm, rev, dly)
    M, S = (x[:, 0] + x[:, 1]) / 2, (x[:, 0] - x[:, 1]) / 2
    S = S - lr4(S, 120, sr, 'low')                                        # 1 Mono-Bass
    d = int(round(0.011 * sr))
    hm = lr4(M, 1200, sr, 'high')
    S = S + 0.85 * np.concatenate([np.zeros(d), hm[:-d]])                # 2 Breite
    x = np.stack([M + S, M - S], 1)
    pre = 10 ** ((-24 - lufs(x, sr)) / 20); x = x * pre                  # definierter Pegel vor dem Kompressor
    wet = compressor(x, sr)
    wet = np.tanh(wet * 1.4) / 1.4                                        # 3 leichte Saettigung
    x = x + 0.45 * wet
    for b, a in (biquad('peak', 58, sr, 2.5, 0.9), biquad('shelf', 9000, sr, 2.5)):
        x = signal.lfilter(b, a, x, axis=0)                               # 4 EQ
    g = 0.0
    for _ in range(8):                                                    # 5 + 6
        y = limiter(softclip(x * 10 ** (g / 20), ceil_db + 2), sr, ceil_db)
        L = lufs(y, sr)
        if abs(L - target) < 0.3: break
        g += target - L
    return y, L
