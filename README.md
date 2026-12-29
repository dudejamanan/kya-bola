# Kya Bola?

**The friend in the next seat who was listening.**

You zone out in a lecture for a minute, and the rest of the hour stops making sense. Tap once, and a friend whispers what you missed, in your language, while the teacher keeps going.

Built for the Sarvam Year-End Hackathon, Open Initiative track.

- **Try it:** [kya-bola.onrender.com](https://kya-bola.onrender.com). It runs on a free server that sleeps when nobody visits, so the first visit can take a few minutes to load. If you see "Bad Gateway", wait and reload.
- **Watch it:** [demo video, 68 seconds, with sound](https://cdn.jsdelivr.net/gh/dudejamanan/kya-bola@c8a354f/media/kya-bola-film.mp4). The app footage is the live site on the sample lecture, and the Hindi whisper you hear is the one it spoke.

**In a hurry?** Put on earphones, press **Play the sample lecture**, let it run for half a minute, then tap the red **Kya bola?** button. About a minute and a half in, the teacher gives an exam hint, and the app nudges you.

## What it does
- **Listens** to a class through the mic, a browser tab or a recording, and shows the live text.
- **Whispers** what you missed when you tap: the last 30 seconds, 1 minute or 2 minutes, in Hindi, Tamil, Telugu, Kannada, Malayalam, Bengali, Marathi, Gujarati, Punjabi, Odia or English.
- **Shows** how far behind the teacher you are, until you are back.
- **Nudges** you when the teacher says something will be in the exam.

## What makes it hard
While you listen to a catch-up, the lecture moves on, so a single summary leaves you behind again. Kya Bola? whispers in shrinking rounds: each covers only what was said during the one before, until you are back with the teacher. See [`app/engine.py`](app/engine.py).

## How Sarvam is used
| Product | Job |
|---|---|
| Saaras v4 realtime | Transcribes the live lecture, including mixed languages |
| Sarvam 105B | Writes the whisper, in 10 Indian languages or English, within a short sentence budget |
| Bulbul v4 flash | Speaks it, sentence by sentence, as it is being written |
| Prism | Drops chatter from the catch-up, and nudges you when the teacher says "this will come in the exam" |

The sample lecture is an original script read by Bulbul (`tools/make_demo.py`).

## Run it
Needs Python 3.11 or newer.

```
pip install -r requirements.txt
```
Copy `.env.example` to `.env` and add your key from [Indus](https://indus.sarvam.ai/key-management). Then:
```
python -m uvicorn app.server:app --port 8000
```
Open http://localhost:8000 and put on earphones.

To try the page without a key, run `python -m tests.offline` and open http://localhost:8001. It uses a scripted lecture and a hummed voice, not Sarvam.

## Tests
```
pip install pytest && python -m pytest tests
```
These run against a stand-in for Sarvam's API, so they check this app's logic, not the quality of Sarvam's output. The ones for the page need [Node](https://nodejs.org), and are skipped without it.

To check real output, install `imageio-ffmpeg`, then run `python tools/check_whispers.py hi,ta` for whispers, `python tools/check_nudges.py` for exam nudges, and `python tools/try_live.py web/demo.mp3` for a timed live run. All three use Sarvam credits, and so does the full evaluation, `python tools/evaluate.py`.

## Does it work?
Tested on Dec 27 on ten excerpts of openly licensed real lectures: 60 catch-ups in seven languages, 90 questions written before any whisper existed. [Method, all runs and every answer](eval/README.md).

**It gets you back quickly.**

| You missed | First sound | Caught up in |
|---|---|---|
| 30 s | 1.2 s | 12 s |
| 60 s | 1.3 s | 21 s |
| 120 s | 1.6 s | 27 s |

Medians of 20 catch-ups each. The slowest took 2.6 s to start and 41 s to finish.

**It does not tell you more than a plain summary would.** Questions about the missed stretch, answered from the text alone:

| | Right (180 answers) |
|---|---|
| Kya Bola? | 49% |
| One plain summary of the same length | **58%** |
| Nothing, just guessing | 30% |

Part of the reason is that the whisper also spends words on what was said after your tap, which these questions do not cover. A single summary skips that, so you would still be behind when it ends.

**It gets things wrong.** 31 of 60 whispers had at least one sentence the checker could not support from the lecture (40 of 278 sentences). The summaries did about the same: 27 of 60. Some are small shifts in meaning, others are plain mistakes, so treat a whisper as a friend's account, not as notes.

**What the test fixed.** The first run scored 40%. The filter for classroom chatter was throwing away half of the real teaching, old lines were being retold, and Hindi whispers of a Telugu class came out in Telugu. Those fixes were made after seeing these same lectures, so 49% may flatter new ones. One Telugu sentence still got through.

## Waiting for pauses
A friend would whisper while the teacher is quiet, so we built that and tested it on the same lectures. It is **off**, because it was not clearly better.

| 59 catch-ups | Talks at once | Waits for pauses |
|---|---|---|
| Talking over the teacher, average | 13.3 s | **11.8 s** |
| Caught up in, median | **21.9 s** | 26.3 s |
| First sound, median | **1.6 s** | 2.5 s |
| Questions right | 46% | 45% |

Real pauses are too short. Of 1,375 pauses of at least 0.3 s in these lectures, half were under 0.6 s and fewer than 1 in 100 lasted 4 s, about the length of a whispered sentence. And while the friend waits, the teacher says more. To try it, open the page with `?pauses=1`. The logic is in [`web/pauses.js`](web/pauses.js). [How it was tested](eval/README.md#waiting-for-pauses).

## Tried on real lectures
One 30 second catch-up on each of six recordings, run in real time on Dec 26. This was a first check, before the evaluation above.

| Recording | Whisper in | First sound | Caught up in |
|---|---|---|---|
| [Vehicle Dynamics 2](https://archive.org/details/vehicledynamics_iit), IIT Madras (CC BY 3.0) | Hindi | 0.7 s | 14 s, 2 rounds |
| [Vehicle Dynamics 5](https://archive.org/details/vehicledynamics_iit), IIT Madras (CC BY 3.0) | Tamil | 0.6 s | 5 s |
| [Study Skills](https://archive.org/details/2010July11_StudySkills_SriShirdiSaiBabaSansthan-Hyderabad), taught in Telugu to a hall (CC BY 3.0) | Telugu | 0.8 s | 8 s |
| [Human Values](https://archive.org/details/20091112_Human_Values_Acad_Staff_College_JNTU), JNTU (public domain) | Hindi | 0.9 s | 8 s |
| [Science fiction](https://archive.org/details/CISRAWLectureSeriesIIAnilMenon), CIS (CC BY-SA 3.0) | English | 0.8 s | 9 s |
| [Histories of the internet](https://archive.org/details/CISRAWLectureSeriesIDr.NishantShah), CIS (CC BY-SA 4.0) | Bengali | 1.0 s | 16 s, 2 rounds |

**What went wrong:** one Hindi whisper pinned the teacher's "not good practice" on the wrong thing, and the Telugu one left out the main example. No long class that switches between Hindi and English has been found under an open licence.

## Limits
- A whisper can be wrong, and a plain summary of the same length tells you more. The numbers are above.
- All testing so far used recordings and automatic checks. There has been no test with students in a real class, and no scored listening test of the voices.
- A classroom microphone is harder than a recording, and has not been measured.
- Classes that switch between Hindi and English have not been tested.
- The live site allows five listeners at once and 15 minutes per session. Sharing a browser tab needs a computer.

## Privacy
The API key stays on the server. Lecture audio goes to Sarvam for transcription, and this app does not save it. Ask before recording a class.

## Related work
[Catchup](https://www.researchgate.net/publication/220879391_Catchup_A_useful_application_of_time-travel_in_meetings) replayed the gist of missed meetings to latecomers. [Peeko](https://jimin.blog/projects/33fb639a-c201-809f-a24b-d1588c4191a2) shows an on-screen "Catch Me Up" for lectures.
