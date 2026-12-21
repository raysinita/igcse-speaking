"""Replicates the browser silence logic (static/index.html, listenForAnswer) on a wav file.
Frames 20 ms. Noise floor = quietest frame in the last 1.5 s (works even if speech starts at 0 ms).
Threshold = min(0.06, max(0.015, floor*3 + 0.005)). Answer ends SILENCE_END_MS after the last loud frame,
provided speech lasted at least MIN_SPEECH_MS. Usage: vad_sim.py file.wav [silence_ms]"""
import wave, struct, math, sys
from collections import deque
SILENCE_END_MS = float(sys.argv[2]) if len(sys.argv) > 2 else 3000
MIN_SPEECH_MS = 350
path = sys.argv[1]
w = wave.open(path)
rate, n = w.getframerate(), w.getnframes()
s = [x / 32768.0 for x in struct.unpack('<%dh' % n, w.readframes(n))]
frame = int(rate * 0.02)
levels = [(i / rate * 1000, math.sqrt(sum(v * v for v in s[i:i + frame]) / frame)) for i in range(0, len(s) - frame, frame)]
window = deque()
speech_start = last_loud = end = None
for t, lvl in levels:
    window.append((t, lvl))
    while window and t - window[0][0] > 1500:
        window.popleft()
    floor = min(l for _, l in window)
    thr = min(0.06, max(0.015, floor * 3 + 0.005))
    if lvl > thr:
        last_loud = t
        if speech_start is None:
            speech_start = t
    if speech_start is not None and t - last_loud > SILENCE_END_MS and last_loud - speech_start >= MIN_SPEECH_MS:
        end = t
        break
if speech_start is None:
    print("no speech detected")
else:
    print(f"speech_start={speech_start:.0f}ms last_loud={last_loud:.0f}ms")
print(f"silence_end={SILENCE_END_MS:.0f}ms -> " + (f"ended at {end:.0f} ms" if end else "never ended (ran to audio end)"))
