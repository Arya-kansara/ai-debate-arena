"""Generates the four small sound effects into static/sounds/ (pure Python, no downloads).
Run once from the project folder:  python tools/make_sounds.py"""
import math, os, random, struct, wave

SR = 22050
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "sounds")
os.makedirs(OUT, exist_ok=True)


def tone(freq, dur, amp=1.0, decay=4.0, partials=((1, 1.0),), vib=0.0, start=0.0, total=None):
    n = int((total or dur) * SR)
    buf = [0.0] * n
    s0 = int(start * SR)
    for i in range(int(dur * SR)):
        j = s0 + i
        if j >= n:
            break
        t = i / SR
        env = math.exp(-decay * t) * min(1.0, t / 0.004)           # fast attack, exponential decay
        f = freq * (1 + vib * math.sin(2 * math.pi * 5.5 * t))
        buf[j] += amp * env * sum(a * math.sin(2 * math.pi * f * r * t) for r, a in partials)
    return buf


def mix(*tracks):
    n = max(len(t) for t in tracks)
    out = [0.0] * n
    for t in tracks:
        for i, v in enumerate(t):
            out[i] += v
    return out


def save(name, samples):
    peak = max(abs(v) for v in samples) or 1
    k = 0.85 / peak
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v * k)) * 32767)) for v in samples))
    print(name, f"{os.path.getsize(os.path.join(OUT, name + '.wav')) // 1024} KB")


BELL = ((1, 1.0), (2.0, 0.55), (2.76, 0.4), (5.4, 0.22), (8.93, 0.1))  # inharmonic partials = metal bell
T = 2.4
save("bell", mix(*[tone(587, 1.7, 1, 2.6, BELL, start=s, total=T) for s in (0.0, 0.5)]))            # ding-ding
save("round", mix(tone(659, 0.5, 0.8, 7, ((1, 1), (2, .3)), total=0.9), tone(988, 0.6, 0.8, 6, ((1, 1), (2, .25)), start=0.16, total=0.9)))
chord = [tone(f, 1.8, 0.5, 2.2, ((1, 1), (2, .35), (3, .15)), vib=0.004, start=0.5, total=2.8) for f in (523, 659, 784, 1047)]
arp = [tone(f, 0.5, 0.8, 5, ((1, 1), (2, .3)), start=i * 0.11, total=2.8) for i, f in enumerate((523, 659, 784, 1047))]
random.seed(7)
sparkle = [tone(random.choice((2093, 2637, 3136)), 0.25, 0.18, 12, start=0.8 + i * 0.17, total=2.8) for i in range(7)]
save("winner", mix(*chord, *arp, *sparkle))
save("draw", mix(tone(392, 0.7, 0.8, 4, ((1, 1), (2, .3)), total=1.9), tone(392, 0.7, 0.8, 4, ((1, 1), (2, .3)), start=0.45, total=1.9),
                tone(262, 1.2, 0.7, 2.5, ((1, 1), (2, .4)), start=0.9, total=1.9), tone(392, 1.0, 0.45, 3, start=0.9, total=1.9)))