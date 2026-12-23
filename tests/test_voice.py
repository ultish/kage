from types import SimpleNamespace

import numpy as np
import pytest

import voice

TEXT = "恥ずかしいけど、その〝10のリスト〟をね。"


def talk(seconds):
    return np.concatenate([np.full(int(voice.SR * seconds), .1, np.float32), np.zeros(voice.SR, np.float32)])


@pytest.mark.parametrize("takes, kept", [([1.4, 2.5, 3], 2.5), ([1.4, 1.6, 1.2, 1.1, 1.3], 1.6)])
def test_takes_that_stop_early_are_redone(monkeypatch, takes, kept):
    left = iter(takes)
    monkeypatch.setattr(voice.WholeWoof, "_take", lambda self, tokens, cap: talk(next(left)))
    woof = voice.WholeWoof.__new__(voice.WholeWoof)
    woof.model, woof.max_spt, woof.stall_s = SimpleNamespace(frames_max=750), .2, 1.2
    wav = woof._piece(TEXT)
    assert len(wav) == len(talk(kept))


def test_stress_marks_are_not_pauses():
    assert voice.ja_front.g2p(TEXT) == voice.ja_front.g2p(TEXT.replace("〝", "").replace("〟", ""))
    assert voice.pitch(TEXT)


@pytest.mark.parametrize("text", ["〟", "」", "…"])
def test_nothing_to_say_is_silent(text):
    assert not voice.WholeWoof.__new__(voice.WholeWoof)._piece(text).any()
