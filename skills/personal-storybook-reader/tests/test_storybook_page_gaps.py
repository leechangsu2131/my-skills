import sys
from pathlib import Path
from types import SimpleNamespace

import av
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import page_gaps


def make_audio(path, parts, rate=16000):
    """parts are (duration seconds, amplitude); zero amplitude is silence."""
    samples = np.concatenate([
        np.zeros(round(duration * rate), dtype=np.int16) if amplitude == 0 else
        (np.sin(2 * np.pi * 220 * np.arange(round(duration * rate)) / rate) * amplitude * 32767).astype(np.int16)
        for duration, amplitude in parts
    ])
    with av.open(str(path), "w", format="wav") as output:
        stream = output.add_stream("pcm_s16le", rate=rate)
        stream.layout = "mono"
        frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="s16", layout="mono")
        frame.sample_rate = rate
        for packet in stream.encode(frame):
            output.mux(packet)
        for packet in stream.encode(None):
            output.mux(packet)
    return samples


def test_quiet_gap_is_relative_and_detected(tmp_path):
    path = tmp_path / "quiet.wav"
    samples = make_audio(path, [(1.0, .025), (2.0, 0), (1.0, .025)])
    gaps = page_gaps._quiet_gaps(samples.astype(np.float32) / 32768, 16000, (1.5, 2.0, 2.5))
    assert len(gaps[1.5]) == 1
    assert 1.9 <= gaps[2.0][0] <= 2.1
    assert gaps[2.5] == []


def test_page_mark_has_issue_014_shape_and_no_transcript(tmp_path):
    path = tmp_path / "sample.tsv"
    page_gaps._write_mark(path, 4200, [1.234, 3.0])
    assert path.read_text(encoding="utf-8") == "v1\t4200\t추정\n1234\n3000\n"


def test_phrase_and_sentence_detection_are_in_memory_only():
    words = [
        SimpleNamespace(word=" 안녕", end=1.0),
        SimpleNamespace(word=" 다음 장 넘기면", end=2.0),
        SimpleNamespace(word=" 좋아요.", end=3.0),
    ]
    phrases, ends = page_gaps._word_analysis(words)
    assert phrases == [2.0]
    assert ends == [3.0]
    assert page_gaps._candidates({2.0: [2.1, 5.0]}, ends, phrases, 2.0) == [2.1, 5.0]


def test_sentence_middle_quiet_is_rejected_and_phrase_is_hidden_for_eval():
    gaps = {2.0: [4.0, 8.0]}
    sentence_ends = [8.0]
    truths = [4.2]
    guesses = page_gaps._candidates(gaps, sentence_ends, [], 2.0, allow_speech=False)
    assert guesses == [8.0]
    assert not page_gaps._near_any(guesses[0], truths, 1.5)


def test_cue_punctuation_is_not_used_as_sentence_boundary():
    words = [SimpleNamespace(word="넘기면.", end=2.0)]
    phrases, sentence_ends = page_gaps._word_analysis(words)
    assert phrases == [2.0]
    assert sentence_ends == []

