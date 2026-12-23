"""Woof speech with an on-disk cache. The model shares one random generator, so generation is serialized."""
import hashlib
import json
import os
import re
import sys
import threading
from pathlib import Path

import numpy as np

import reading

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "vendor" / "woof"))
from underdog_woof_ja import SR, VOICES, Woof, _stall, ja_front  # noqa: E402

ja_front.pyopenjtalk = reading  # Woof takes its phonemes from the same readings that Kage shows

MODEL_REV = "9fed74df+tsqyomi6+whole"
_lock = threading.Lock()
_loaded: dict[str, Woof] = {}
TAKES = 5
TOO_SHORT = .052  # seconds of speech per sound; whole sentences run about .066, ones the voice abandons under .05


def pace(wav: np.ndarray, text: str) -> float:
    """Seconds of actual speech per sound in the text, leaving out pauses."""
    n = SR // 50
    loud = np.sqrt((wav[:len(wav) // n * n].reshape(-1, n) ** 2).mean(axis=1)) > .01
    sounds = sum(t in ja_front.PHONES for t in ja_front.g2p(text).split())
    return float(loud.sum() / 50 / max(1, sounds))


class WholeWoof(Woof):
    """Woof redraws takes that run on or stall. This also redraws ones that stop partway through the sentence."""

    def _take(self, tokens: str, cap: int) -> np.ndarray:
        latents = self.model.latents(tokens, temp=self.temp, eos=self.eos, max_frames=cap)
        return self.model.dec(latents * self.model.std + self.model.mean)

    def _piece(self, text):
        tokens = ja_front.g2p(text)
        if not set(tokens.split()) & set(ja_front.PHONES):
            return np.zeros(SR // 10, np.float32)  # a closing mark left on its own after 。
        count = len(tokens.split())
        cap = min(int(self.model.frames_max), 5 * count + 12)
        best = None
        for _ in range(TAKES):
            wav = self._take(tokens, cap)
            stall, said = _stall(wav), pace(wav, text)
            long = len(wav) / SR / count > self.max_spt
            score = (said < TOO_SHORT, (stall >= self.stall_s) + long, max(0, TOO_SHORT - said), stall)
            if best is None or score < best[0]:
                best = (score, wav)
            if not any(score[:2]):
                break
        return best[1]


def speech_bounds(wav: np.ndarray) -> tuple[float, float]:
    """Seconds where speech starts and ends, ignoring silence around it."""
    loud = np.nonzero(np.abs(wav) > 0.02)[0]
    return (float(loud[0] / SR), float(loud[-1] / SR)) if len(loud) else (0.0, len(wav) / SR)


def speak(text: str, voice: str, cache: Path) -> tuple[Path, tuple[float, float]]:
    key = hashlib.sha256(f"{MODEL_REV}|{voice}|{text}".encode()).hexdigest()[:32]
    wav_path, meta = cache / f"{key}.wav", cache / f"{key}.json"
    if not meta.exists():
        with _lock:
            if not meta.exists():
                cache.mkdir(parents=True, exist_ok=True)
                if voice not in _loaded:
                    _loaded[voice] = WholeWoof(voice=voice)
                wav = _loaded[voice](text, seed=0)
                part = cache / f"{key}.part"
                Woof.save(str(part), wav)
                os.replace(part, wav_path)
                meta.write_text(json.dumps(speech_bounds(wav)))
    return wav_path, tuple(json.loads(meta.read_text()))


def _moras(kana: str) -> list[str]:
    return re.findall(r"[^ゃゅょぁぃぅぇぉゎ][ゃゅょぁぃぅぇぉゎ]?", kana)


def pitch(text: str) -> list[dict]:
    """The pitch the voice is given: accent phrases of [mora, is it high]. Empty if it can't be lined up with the kana."""
    kana = []
    for w in reading.words(ja_front.prenorm(text)):
        if not w["mora_size"]:
            continue
        shown = _moras(reading.spelled(w))
        if len(shown) != w["mora_size"]:
            shown = _moras(reading.hiragana(w["pron"].replace("’", "")))
        kana += shown
    phrases, highs, high = [], [], False
    for token in [*ja_front.g2p(text).split(), "$"]:
        if token in ("^", "$", "?", "_", "#"):
            if highs:
                phrases.append({"highs": highs, "pause": token == "_"})
            highs, high = [], False
        elif token == "[":
            high = True
        elif token == "]":
            if len(highs) == 1:
                highs[0] = True  # the fall comes straight after the first mora, so that one is high
            high = False
        elif token in ("a", "i", "u", "e", "o", "N", "cl"):
            highs.append(high)
    if sum(len(p["highs"]) for p in phrases) != len(kana):
        return []
    left = iter(kana)
    return [{"moras": [[next(left), h] for h in p["highs"]], "pause": p["pause"]} for p in phrases]
