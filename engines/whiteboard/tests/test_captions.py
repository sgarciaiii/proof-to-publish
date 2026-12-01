"""Caption tests: the SRT is read back the way a player would read it, so the instrument is a parse, not the writer's own list."""
import re

import pytest

import captions

CUE = re.compile(
    r"(\d+)\n(\d\d):([0-5]\d):([0-5]\d),(\d{3}) --> (\d\d):([0-5]\d):([0-5]\d),(\d{3})\n(.+)\n\n"
)


def to_s(h, m, s, ms):
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def read_srt(path):
    """[(index, start_s, end_s, text)] in file order; fails if any byte of the file is not a well-formed cue."""
    text = path.read_text()
    cues = [(int(m[1]), to_s(*m.group(2, 3, 4, 5)), to_s(*m.group(6, 7, 8, 9)), m[10]) for m in CUE.finditer(text)]
    assert "".join(m.group(0) for m in CUE.finditer(text)) == text, f"malformed SRT:\n{text}"
    return cues


def say(sentence_text, start=0.0, dur=0.3, gap=0.05):
    """Words with real-looking times: one {w, t0, t1} per token of the text."""
    out, t = [], start
    for tok in sentence_text.split():
        out.append({"w": tok, "t0": round(t, 3), "t1": round(t + dur, 3)})
        t += dur + gap
    return out


NARRATION = (
    "So you see a camera, and the person near the door. Then the camera sees the same door again, "
    "but this time nobody is standing there? Fine. That is what the alert is for!"
)


def test_srt_has_no_overlaps_and_covers_words(tmp_path):
    words = say(NARRATION, start=0.4)
    out = tmp_path / "film.srt"
    captions.write(words, out)
    cues = read_srt(out)

    assert [c[0] for c in cues] == list(range(1, len(cues) + 1))
    for prev, cur in zip(cues, cues[1:]):
        assert cur[1] >= prev[2], f"cue {cur[0]} starts at {cur[1]} before cue {prev[0]} ends at {prev[2]}"
    for _, start, end, text in cues:
        assert start < end
        assert len(text) <= 42, f"{text!r} is {len(text)} characters"
    # every word is inside exactly one cue, and that cue runs from its first word's t0 to its last word's t1
    spans = []
    i = 0
    for _, start, end, text in cues:
        n = len(text.split())
        first, last = words[i], words[i + n - 1]
        assert start == pytest.approx(first["t0"], abs=0.0006) and end == pytest.approx(last["t1"], abs=0.0006)
        assert [w["w"] for w in words[i:i + n]] == text.split()
        spans.append(n)
        i += n
    assert i == len(words), "some words are in no cue"


def test_breaks_at_sentence_ends_even_when_the_next_sentence_would_fit(tmp_path):
    out = tmp_path / "a.srt"
    captions.write(say("Hello there. How are you? Fine!"), out)
    assert [c[3] for c in read_srt(out)] == ["Hello there.", "How are you?", "Fine!"]


def test_a_closing_quote_after_the_full_stop_still_ends_the_sentence(tmp_path):
    out = tmp_path / "a.srt"
    captions.write(say('He said "stop." Then we did.'), out)
    assert [c[3] for c in read_srt(out)] == ['He said "stop."', "Then we did."]


def test_a_comma_or_a_decimal_does_not_end_a_sentence(tmp_path):
    out = tmp_path / "a.srt"
    captions.write(say("It takes 3.5 seconds, then it stops"), out)
    assert [c[3] for c in read_srt(out)] == ["It takes 3.5 seconds, then it stops"]


def test_breaks_at_max_chars_and_fills_each_cue(tmp_path):
    text = "this sentence has no full stop anywhere so only the width can break it into cues that read well"
    words = say(text)
    out = tmp_path / "a.srt"
    captions.write(words, out)
    cues = read_srt(out)
    assert len(cues) > 1
    for (_, _, _, a), (_, _, _, b) in zip(cues, cues[1:]):
        assert len(a) <= 42
        # greedy: the next cue's first word would not have fitted on this one
        assert len(a) + 1 + len(b.split()[0]) > 42, f"{a!r} had room for {b.split()[0]!r}"


@pytest.mark.parametrize("tokens, cues", [
    (["aaaa", "bbbbb", "c"], ["aaaa bbbbb", "c"]),          # 10 characters fit exactly in 10
    (["aaaa", "bbbb", "c"], ["aaaa bbbb", "c"]),            # 11 do not
])
def test_the_limit_is_inclusive_to_the_character(tmp_path, tokens, cues):
    out = tmp_path / "a.srt"
    captions.write(say(" ".join(tokens)), out, max_chars=10)
    assert [c[3] for c in read_srt(out)] == cues


@pytest.mark.parametrize("limit", [20, 42, 60])
def test_max_chars_is_the_limit_asked_for(tmp_path, limit):
    out = tmp_path / "a.srt"
    captions.write(say(NARRATION), out, max_chars=limit)
    cues = read_srt(out)
    assert max(len(c[3]) for c in cues) <= limit
    assert max(len(c[3]) for c in cues) > limit - 12, "cues are far shorter than the limit allows"


def test_a_word_longer_than_the_limit_gets_a_cue_of_its_own(tmp_path):
    long = "x" * 50
    out = tmp_path / "a.srt"
    captions.write(say(f"see {long} now"), out)
    assert [c[3] for c in read_srt(out)] == ["see", long, "now"]


def test_times_roll_over_cleanly(tmp_path):
    out = tmp_path / "a.srt"
    captions.write([{"w": "late", "t0": 59.9996, "t1": 3723.5}], out)
    ((_, start, end, _),) = read_srt(out)
    assert out.read_text().splitlines()[1] == "00:01:00,000 --> 01:02:03,500"
    assert (start, end) == (60.0, 3723.5)


def test_overlapping_word_times_never_make_overlapping_cues(tmp_path):
    # a transcriber's habit: a word's end runs a little into the next word's start; one pair even starts together
    words = [
        {"w": "One.", "t0": 1.0, "t1": 1.6}, {"w": "Two.", "t0": 1.5, "t1": 2.0},
        {"w": "Three.", "t0": 2.0, "t1": 2.0 + 0.4}, {"w": "Four.", "t0": 2.0, "t1": 2.9},
    ]
    out = tmp_path / "a.srt"
    captions.write(words, out)
    cues = read_srt(out)
    assert [c[3] for c in cues] == ["One.", "Two.", "Three.", "Four."]
    for prev, cur in zip(cues, cues[1:]):
        assert cur[1] >= prev[2]
    assert all(c[1] < c[2] for c in cues)
    assert cues[0][2] == pytest.approx(1.5)


def test_creates_the_folder_it_writes_into(tmp_path):
    out = tmp_path / "out" / "film.srt"
    captions.write(say("Hi there."), out)
    assert out.is_file()


@pytest.mark.parametrize("words, why", [
    ([], "no words"),
    ([{"w": "b", "t0": 2.0, "t1": 2.5}, {"w": "a", "t0": 1.0, "t1": 1.5}], "time order"),
    ([{"w": "a", "t0": 2.0, "t1": 1.0}], "ends before"),
    ([{"w": "a", "t0": 1.0}], "{w, t0, t1}"),
    ([{"w": "a", "t0": float("nan"), "t1": 1.0}], "{w, t0, t1}"),
])
def test_bad_words_fail_with_cause_and_fix(tmp_path, words, why):
    with pytest.raises(SystemExit) as e:
        captions.write(words, tmp_path / "a.srt")
    assert why in str(e.value) and "Fix:" in str(e.value)
    assert not (tmp_path / "a.srt").exists()


def test_a_limit_that_cannot_hold_a_word_is_refused(tmp_path):
    with pytest.raises(SystemExit) as e:
        captions.write(say("Hi."), tmp_path / "a.srt", max_chars=0)
    assert "max_chars" in str(e.value) and "Fix:" in str(e.value)
