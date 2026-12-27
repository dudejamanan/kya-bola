"""Does Prism nudge on real exam hints, and stay quiet when a teacher is just writing?"""
import asyncio
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).parent.parent))
from app.engine import CHATTER, EXAM_NUDGE  # noqa: E402
from app.sarvam import Sarvam  # noqa: E402
from app.server import api_key  # noqa: E402

HINTS = [
    "This definition will definitely come in the exam, so please write it down.",
    "This is a very common five mark question.",
    "Remember this formula, it is very important for your end sem.",
    "Every year they ask this derivation in GATE.",
    "ये exam में ज़रूर आएगा, लिख लो।",
    "इसको याद रखना, बहुत important है।",
    "Please note this down, I will ask it in the quiz.",
    "இது exam-ல கண்டிப்பா வரும்.",
    "Mark this topic as important, last year it came for ten marks.",
    "Don't forget this point, students always lose marks here.",
    # added after the wording and threshold were chosen
    "You should be able to prove this theorem in the final paper.",
    "Learn this table by heart.",
    "ఇది పరీక్షలో తప్పకుండా వస్తుంది.",
    "Pichle saal ye das number ka aaya tha.",
]
ORDINARY = [      # the first six were really said in IIT Madras lectures
    "Theory of ground vehicles and just write that down as CHI.",
    "We can write down this as a coefficient.",
    "And draw the free body diagram for the tractor.",
    "Okay, which can be written as.",
    "Actually, it's not a force, it's a pseudo force.",
    "See up to this it's not very difficult to understand, all the forces that are going to act.",
    "Let me write the equation on the board.",
    "Note that the slope is negative here.",
    "This is an important property of hash functions, so collisions become rare.",
    "Remember in the last class we discussed arrays.",
    "अब इस equation को ऐसे लिखते हैं।",
    "The exam cell has changed the timetable for Friday.",
    # added after the wording and threshold were chosen
    "So mark this point as A and the other one as B.",
    "Take down the values of x and y from the table.",
    "We will test this hypothesis with an experiment.",
    "He was a very important man in the history of physics.",
    "इस formula में mass को m लिखेंगे।",
]


async def main():
    api = Sarvam(api_key())
    few = asyncio.Semaphore(6)

    async def one(text):
        async with few:
            return await api.judge(text)

    scores = await asyncio.gather(*map(one, HINTS + ORDINARY))
    await api.close()
    wrong = 0
    for i, (text, (chatter, exam)) in enumerate(zip(HINTS + ORDINARY, scores)):
        hint = i < len(HINTS)
        bad = hint != (exam >= EXAM_NUDGE)
        wrong += bad
        print(f"exam {exam:.2f} chatter {chatter:.2f} {'WRONG' if bad else 'ok   '} "
              f"{'dropped as chatter ' if chatter >= CHATTER and not hint else ''}{text}")
    print(f"{wrong} of {len(scores)} nudges wrong")


asyncio.run(main())
