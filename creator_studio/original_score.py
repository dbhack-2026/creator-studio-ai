"""Deterministic original ambient score; no samples, network or extra dependencies."""
import array
import json
import math
import sys
import wave
from pathlib import Path

def generate(root: Path, seconds: int = 60):
    if not isinstance(seconds, int) or not 1 <= seconds <= 60:
        raise ValueError("Score duration must be 1–60 seconds")
    root.mkdir(parents=True, exist_ok=True)
    rate = 24000
    chords = ((110,164.81,220,261.63),(98,146.83,196,246.94),
              (82.41,123.47,164.81,220),(130.81,196,261.63,329.63))
    tau = math.tau
    samples = array.array("h")
    for i in range(rate * seconds):
        t = i / rate
        beat = t % 8
        chord = chords[int(t // 8) % len(chords)]
        envelope = min(1, beat / 1.5, (8-beat)/1.5)
        pad = sum(math.sin(tau*f*t) + .12*math.sin(tau*f*2*t)
                  for f in chord) / 4
        pulse = math.sin(tau*chord[0]*t) * math.exp(-4*(t % 2))
        gain = min(1, t, seconds-t)
        samples.append(int(32767 * gain * (.17*envelope*pad + .04*pulse)))
    if sys.byteorder != "little":
        samples.byteswap()
    path = root / "ambient.wav"
    with wave.open(str(path), "wb") as out:
        out.setparams((1,2,rate,0,"NONE","not compressed"))
        out.writeframes(samples.tobytes())
    (root/"music.json").write_text(json.dumps({"file":path.name,
        "license":"original","source":"Creator Studio procedural ambient score",
        "photographer":"Creator Studio AI"}), encoding="utf-8")
    return path
