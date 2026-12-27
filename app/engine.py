"""The catch-up engine: what was missed, how long to whisper, when to stop.

While you listen to a whisper the lecture moves on, so one summary always
leaves you behind again. Each round therefore covers only what was said during
the round before it, and is shorter. With delay L and compression r the gap
goes g -> L + r*g, which shrinks towards L / (1 - r).
"""
import re
from dataclasses import dataclass, field

COMPRESSION = 0.35       # whisper seconds per missed second
MIN_WHISPER_S = 4.0
MAX_WHISPER_S = 16.0
LIVE_GAP_S = 10.0        # closer than this counts as caught up
MAX_ROUNDS = 3
SENTENCE_WORDS = 10
LONG_WORD_LIMIT = 8      # words a sentence in languages that join words together
SPARE_SENTENCES = 1      # the model may run over by this many
SENTENCE_S = 4.0         # to speak one, measured with tools/check_whispers.py
CHATTER = 0.9            # surer than this that the teacher is only running the room: drop it...
EXAM_NUDGE = 0.6         # ...unless the teacher flagged it as important
MAX_LOOKBACK_S = 300


@dataclass
class Line:
    start: float
    end: float
    text: str
    chatter: float | None = None   # Prism: chance the teacher is only running the room
    exam: float = 0.0              # Prism: chance the teacher flagged it as important


@dataclass
class Transcript:
    lines: list[Line] = field(default_factory=list)
    partial: str = ""

    def add(self, start, end, text):
        line = Line(start, max(end, start), text.strip())
        self.lines.append(line)
        self.partial = ""
        return line

    def between(self, start, end):
        return [l for l in self.lines if l.end > start and l.start < end]

    def missed(self, start, end):
        """Text said in the window, without chatter, plus words still in flight."""
        keep = [l.text for l in self.between(start, end)
                if l.chatter is None or l.chatter < CHATTER or l.exam >= EXAM_NUDGE]
        if self.partial:
            keep.append(self.partial)
        return " ".join(keep).strip()

    def exam_hints(self, start, end):
        return " ".join(l.text for l in self.between(start, end) if l.exam >= EXAM_NUDGE)


def whisper_seconds(gap):
    return min(MAX_WHISPER_S, max(MIN_WHISPER_S, gap * COMPRESSION))


def whisper_sentences(gap):
    return max(1, round(whisper_seconds(gap) / SENTENCE_S))


def room_for_more(said, seconds, gap):
    """Speak another sentence? Extra ones only if the whisper is still short."""
    want = whisper_sentences(gap)
    return said < want or (said < want + SPARE_SENTENCES and seconds < 0.8 * whisper_seconds(gap))


def another_round(rounds_done, gap, text):
    return rounds_done < MAX_ROUNDS and gap > LIVE_GAP_S and bool(text)


_END = re.compile(r"(?<=[.!?।॥])\s+")
_INITIAL = re.compile(r"\b[A-Z][a-z]+ [A-Z]\.$")         # "Thomas D." is half a name, not a sentence


def split_sentences(buffer):
    """Complete sentences ready to be spoken, and the unfinished rest."""
    parts = []
    for p in _END.split(buffer):
        if parts and _INITIAL.search(parts[-1]):
            parts[-1] += " " + p
        else:
            parts.append(p)
    return [p.strip() for p in parts[:-1] if p.strip()], parts[-1]


SCRIPTS = {"hi": 0x0900, "mr": 0x0900, "bn": 0x0980, "pa": 0x0A00, "gu": 0x0A80, "od": 0x0B00,
           "ta": 0x0B80, "te": 0x0C00, "kn": 0x0C80, "ml": 0x0D00}


def wrong_script(text, lang):
    """Mostly in another Indian script? The model can slip into the teacher's language."""
    blocks = [ord(c) & ~0x7F for c in text if 0x0900 <= ord(c) < 0x0D80 and c not in "।॥"]
    other = sum(b != SCRIPTS.get(lang) for b in blocks)
    return other > 3 and other > len(blocks) / 2
