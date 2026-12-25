# Kya Bola?

**The friend in the next seat who was listening.**

You zone out in a lecture for a minute, and the rest of the hour stops making sense. Tap once, and a friend whispers what you missed, in your language, while the teacher keeps going.

Built for the Sarvam Year-End Hackathon.


**[Watch the 30 second demo](https://x.com/Unemployerr/status/2136473215388221896)**, or [download it](media/kya-bola-demo.mp4). It shows the real app on the sample lecture.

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
These run against a stand-in for Sarvam's API, so they check this app's logic, not the quality of Sarvam's output.

To check real output, install `imageio-ffmpeg`, then run `python tools/check_whispers.py hi,ta` for whispers and `python tools/try_live.py web/demo.mp3` for a timed live run. Both use Sarvam credits.

## Privacy
The API key stays on the server. Lecture audio goes to Sarvam for transcription, and this app does not save it. Ask before recording a class.

## Related work
[Catchup](https://www.researchgate.net/publication/220879391_Catchup_A_useful_application_of_time-travel_in_meetings) replayed the gist of missed meetings to latecomers. [Peeko](https://jimin.blog/projects/33fb639a-c201-809f-a24b-d1588c4191a2) shows an on-screen "Catch Me Up" for lectures.
