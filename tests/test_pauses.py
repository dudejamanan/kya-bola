"""web/pauses.js, run by Node on made-up lectures: a hum that starts and stops."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs Node")

SETUP = """
import { Ear, Timing, RULES, phrases, RATE } from "%s";
const sound = (...parts) => {                       // seconds, hum or quiet, in turn
  const x = [];
  parts.forEach((s, i) => { for (let k = 0; k < s * RATE; k++) x.push((i %% 2 ? 20 : 6000) * Math.sin(k * .06)); });
  return Int16Array.from(x);
};
const times = (n, parts) => Array(n).fill(parts).flat();
const play = (ear, timing, pcm) => {                // feeds 0.1 s at a time, returns when each phrase started
  const out = [];
  for (let i = 0; i < pcm.length; i += 1600) { ear.hear(pcm.subarray(i, i + 1600)); out.push(...timing.next(ear.now).map(p => p.at)); }
  return out;
};
const show = x => console.log(JSON.stringify(x));
""" % (ROOT / "web" / "pauses.js").as_uri()


def js(code):
    r = subprocess.run(["node", "--input-type=module", "-"], input=SETUP + code, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_pauses_are_found_and_measured():
    pauses, share = js("const ear = new Ear(); ear.hear(sound(...times(10, [3, 1]))); show([ear.pauses, ear.share]);")
    assert len(pauses) >= 8 and all(abs(long - 1) < .1 for _, long in pauses)
    assert .15 < share < .3


def test_time_left_shrinks_as_a_pause_goes_on():
    early, late = js("""const ear = new Ear(); ear.hear(sound(...times(10, [3, 1]), 3, .3)); const a = ear.left;
        ear.hear(sound(0, .5)); show([a, ear.left]);""")
    assert abs(early - .7) < .1 and abs(late - .2) < .1


def test_a_sentence_waits_for_the_pause():
    start = js("""const ear = new Ear(), t = new Timing(ear); ear.hear(sound(...times(10, [3, 1]), .5));
        t.add({ seconds: 2, first: true }); show(play(ear, t, sound(2.5, 1)));""")
    assert len(start) == 1 and 43 < start[0] < 43.5        # the teacher stops at 43


def test_it_does_not_wait_for_ever():
    start = js("""const ear = new Ear(), t = new Timing(ear); ear.hear(sound(...times(10, [3, 1]), .5));
        t.add({ seconds: 2, first: true }); show(play(ear, t, sound(20)));""")
    assert 40.5 + 2.9 < start[0] < 40.5 + 3.3              # RULES.wait


def test_a_teacher_who_never_pauses_is_talked_over_at_once():
    start = js("""const ear = new Ear(), t = new Timing(ear); ear.hear(sound(...times(4, [14, .5]), 1));
        t.add({ seconds: 2, first: true }); show(play(ear, t, sound(5)));""")
    assert start[0] < 59.3                                 # 59 s in when asked


def test_it_stops_between_phrases_when_the_teacher_starts_again():
    a, b = js("""const ear = new Ear(), t = new Timing(ear); ear.hear(sound(...times(10, [3, 1]), 3, .3));
        t.add({ seconds: 1.5, first: true }, { seconds: 1, first: false }); show(play(ear, t, sound(0, .7, 5)));""")
    assert b - a > 1.5 + .4                                # held for up to RULES.hold


def test_a_sentence_is_cut_at_its_silences_only():
    parts = js("show(phrases(Float32Array.from(sound(1, .3, 1, .05, 1)), RATE));")
    assert len(parts) == 2 and parts[0][1] < 1.1 and 1.2 < parts[1][0] < 1.3
    assert len(js("show(phrases(Float32Array.from(sound(1, .3, .2)), RATE));")) == 1       # no lone word


def page(query):
    """The page's own script in a pretend browser (tests/page.mjs)."""
    r = subprocess.run(["node", str(ROOT / "tests" / "page.mjs"), query], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["error"] == "" and "Caught up" in out["texts"][1] and out["texts"][2].startswith("One. Two. ")
    return out


def test_the_page_talks_at_once_by_default():
    out = page("")
    assert out["played"] == [[40.53, 0, 2.5], [43.03, 0, 2.5]]
    assert out["sent"][-1] == {"at": 43.6, "type": "nearly_done", "waited": 0}


def test_the_page_can_wait_for_pauses():
    out = page("?pauses=1")
    assert len(out["played"]) == 4 and 43 < out["played"][0][0] < 43.4        # the teacher stops at 43
    assert 2 < out["sent"][-1]["waited"] < 6
