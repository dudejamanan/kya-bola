import pytest

from app.engine import (LIVE_GAP_S, room_for_more, MAX_ROUNDS, Transcript, another_round,
                        split_sentences, whisper_seconds, wrong_script)


@pytest.mark.parametrize("missed", [15, 45, 60, 120, 300])
@pytest.mark.parametrize("delay", [1, 2, 3])
def test_always_catches_up_with_the_live_lecture(missed, delay):
    gap, rounds = missed, 0
    while rounds == 0 or another_round(rounds, gap, "text"):
        gap = delay + whisper_seconds(gap)
        rounds += 1
    assert rounds <= MAX_ROUNDS
    assert gap <= LIVE_GAP_S


def test_window_drops_chatter_and_keeps_words_in_flight():
    t = Transcript()
    t.add(0, 5, "old")
    t.add(5, 10, "attendance please").chatter = 0.97
    t.add(10, 15, "hash tables").chatter = 0.03
    t.add(15, 20, "not judged yet")
    t.partial = "the load fac"
    assert t.missed(5, 22) == "hash tables not judged yet the load fac"


def test_exam_hints_survive_the_chatter_filter():
    t = Transcript()
    hint = t.add(0, 5, "this will come in the exam")
    hint.chatter, hint.exam = 0.95, 0.97
    assert "exam" in t.missed(0, 6)
    assert "exam" in t.exam_hints(0, 6) and not t.exam_hints(6, 9)


def test_line_across_the_boundary_is_not_lost():
    t = Transcript()
    t.add(8, 12, "straddles")
    assert t.missed(10, 20) == "straddles"


def test_sentences_split_in_indian_scripts_too():
    assert split_sentences("Suno। Hash table. Load fac") == (["Suno।", "Hash table."], "Load fac")
    assert split_sentences("load factor 0.7 hai") == ([], "load factor 0.7 hai")


def test_initials_do_not_end_a_sentence():
    assert split_sentences("Thomas D. Zengotita wrote it. Next") == (["Thomas D. Zengotita wrote it."], "Next")
    assert split_sentences("by Thomas D. ") == ([], "by Thomas D. ")
    assert split_sentences("the slot is X. Next") == (["the slot is X."], "Next")


def test_fragments_of_real_teaching_are_kept():
    t = Transcript()
    t.add(0, 1, "Oversteered.").chatter = 0.6
    assert t.missed(0, 2) == "Oversteered."


def test_extra_sentence_only_when_there_is_time():
    assert room_for_more(2, 20.0, 30)          # never cut below what was asked for
    assert room_for_more(3, 5.0, 30)           # short so far: one more is fine
    assert not room_for_more(3, 10.0, 30)      # already long enough
    assert not room_for_more(4, 5.0, 30)       # never two extra


def test_wrong_language_is_noticed():
    assert wrong_script("ఆ అమ్మాయికి 15 వరకు tables వచ్చు", "hi")
    assert not wrong_script("15 तक के tables आते हैं।", "hi")
    assert not wrong_script("Load factor হলো ভাগফল।", "bn")          # the danda belongs to Devanagari
    assert not wrong_script("Two keys, one slot.", "ta") and wrong_script("एक ही slot मिला", "en")
