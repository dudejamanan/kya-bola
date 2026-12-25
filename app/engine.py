"""The catch-up engine: what was missed, how long to whisper, when to stop.

While you listen to a whisper the lecture moves on, so one summary always
leaves you behind again. Each round therefore covers only what was said during
the round before it, and is shorter. With delay L and compression r the gap
goes g -> L + r*g, which shrinks towards L / (1 - r).
"""
import re
from dataclasses import dataclass, field

COMPRESSION = 0.20       # whisper seconds per missed second
MIN_WHISPER_S = 3.0
MAX_WHISPER_S = 14.0
LIVE_GAP_S = 8.0         # closer than this counts as caught up
MAX_ROUNDS = 3
WORDS_PER_S = 2.4
CHATTER = 0.3            # below this chance of being course content, drop it
MAX_LOOKBACK_S = 300


@dataclass
class Line:
    start: float
    end: float
    text: str
    content: float | None = None   # Prism: chance this is course content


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
                if l.content is None or l.content >= CHATTER]
        if self.partial:
            keep.append(self.partial)
        return " ".join(keep).strip()

    def before(self, start, seconds=60):
        return " ".join(l.text for l in self.between(start - seconds, start) if l.end <= start)


def whisper_seconds(gap):
    return min(MAX_WHISPER_S, max(MIN_WHISPER_S, gap * COMPRESSION))


def whisper_words(gap):
    return round(whisper_seconds(gap) * WORDS_PER_S)


def another_round(rounds_done, gap, text):
    return rounds_done < MAX_ROUNDS and gap > LIVE_GAP_S and bool(text)


_END = re.compile(r"(?<=[.!?।॥])\s+")


def split_sentences(buffer):
    """Complete sentences ready to be spoken, and the unfinished rest."""
    parts = _END.split(buffer)
    return [p.strip() for p in parts[:-1] if p.strip()], parts[-1]
