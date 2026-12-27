# How well does it work?

An automatic evaluation on real lectures, run on Dec 27, 2026. The main README has the results in brief.

## Method
1. **Lectures.** 340 seconds from each lecture in [`sources.json`](sources.json), all openly licensed on archive.org. Excerpts start 20 minutes in (2 minutes for one short talk), away from the parts used to tune the prompts.
2. **Listening.** Each excerpt was streamed once to Saaras in real time. [`lectures/`](lectures) keeps every event and when it arrived. The audio is not in this repo.
3. **Questions.** Written by Claude, the AI model that helped build this, from the transcripts of the missed stretches and committed before any whisper was made: 2 for a 30 second gap, 3 for 60, 4 for 120. Every version gets the same questions.
4. **Whispers.** The app's own session code ran on the kept events, with real calls to Sarvam 105B and Bulbul. A stand-in for the browser tapped, "played" each whisper for its real length, and asked for the next. A connection to Sarvam was already open at the tap only when the live app would have had one. Each gap was whispered in Hindi and in one other language.
5. **Summary to compare with.** The same model summarised the same missed stretch in the same language, at about the same number of letters as the whole whisper.
6. **Is it enough?** Sarvam 105B answered the questions from the note alone, guessing when it had to, then marked the answers against the right ones. "Nothing" is the same with an empty note, so it shows how much is guesswork.
7. **Is it true?** Sarvam 105B checked every sentence against the transcript.

## Results
Three runs of the same 60 catch-ups and 90 questions, with the app changed in between. The first is the app as it was that morning.

| | First | Second | Third |
|---|---|---|---|
| Whisper: questions right | 40% | 48% | **49%** |
| Plain summary: questions right | 53% | 59% | **58%** |
| Nothing: questions right | 28% | 27% | **30%** |
| Whisper minus summary, 95% range | -21 to -7 | -23 to -2 | **-16 to 0** |
| Whispers with an unsupported sentence | 34 of 60 | 31 of 60 | **31 of 60** |
| Summaries with an unsupported sentence | 24 of 60 | 28 of 60 | **27 of 60** |
| Median first sound | 1.6 s | 1.3 s | **1.4 s** |
| Median time to catch up | 21.5 s | 21.1 s | **20.3 s** |
| Sentences in the wrong language | 9 of 285 | 5 of 287 | **1 of 278** |

Catching up is timed from the tap to the end of the last whispered word. By then the teacher had moved on a median of 8 seconds since the last thing whispered, and 41 of 60 catch-ups ended within 10 seconds of the teacher.

By gap, third run: 30 s, whisper 55%, summary 68%. 60 s, 48% and 60%. 120 s, 48% and 51%.

### What changed
- **After the first run:** Prism had been asked whether each line was subject matter, which failed for fragments and dropped 175 of 362 lines. It is now asked only whether the teacher is running the room, and drops 7 of 514. The prompt asks for facts rather than "the teacher talked about". The connection to Sarvam stays open.
- **After the second run:** lines from before the gap are no longer sent, because they were being whispered again. A whisper in the wrong language is written again.

## How far to trust this
- **The summary moved 6 points between the first two runs with no change to it.** Differences that small mean nothing. The gain from 40% to 49% is only a little larger than that.
- **The fixes were made after seeing these lectures.** Expect new lectures to do somewhat worse.
- **One model did everything.** Sarvam 105B wrote, answered, marked and checked. Claude, which also helped build the app and wrote the questions, read random samples. It agreed with 47 of 50 marks in the first run and 43 of 50 in the third, where the marking was too strict on both sides. In the first run it agreed with 18 of 25 flagged sentences and 33 of 35 passed ones, so the checker flags a little too much.
- **No person has listened to these whispers and answered questions.** Reading text is easier than hearing it over a teacher.
- **Few subjects.** Three of the ten excerpts are one engineering course, and two are by one speaker. The 95% ranges resample whole lectures for this reason.
- **The right answers come from Saaras transcripts**, so its mistakes count as what the teacher said.
- **Timing came from one laptop in India**, with five listeners at once.

## Lectures
The transcripts here are excerpts, transcribed by Saaras, under each lecture's own licence.

| Lecture | By | Licence |
|---|---|---|
| [Vehicle Dynamics 3](https://archive.org/details/vehicledynamics_iit) | R. Krishnakumar, IIT Madras | CC BY 3.0 |
| [Vehicle Dynamics 12](https://archive.org/details/vehicledynamics_iit) | R. Krishnakumar, IIT Madras | CC BY 3.0 |
| [Vehicle Dynamics 20](https://archive.org/details/vehicledynamics_iit) | R. Krishnakumar, IIT Madras | CC BY 3.0 |
| [Study Skills](https://archive.org/details/2010July11_StudySkills_SriShirdiSaiBabaSansthan-Hyderabad) | V. Viswanadham | CC BY 3.0 |
| [Human Values](https://archive.org/details/20091112_Human_Values_Acad_Staff_College_JNTU) | V. Viswanadham, JNTU | public domain |
| [Science fiction](https://archive.org/details/CISRAWLectureSeriesIIAnilMenon) | Anil Menon, CIS | CC BY-SA 3.0 |
| [Histories of the internet](https://archive.org/details/CISRAWLectureSeriesIDr.NishantShah) | Nishant Shah, CIS | CC BY-SA 4.0 |
| [Trusteeship and Philanthropy](https://archive.org/details/trusteeship) | Peter Ronald deSouza, Goa Business School | CC BY 4.0 |
| [Personality Development (in Hindi)](https://archive.org/details/PersonalityDevelopmenthindi001) | Shastri JC Philip | public domain |
| [Life after Marx and Markets](https://archive.org/details/BadriSeshadriS.GurumurthyonLifeafterMarxandMarkets) | S. Gurumurthy, recorded by Badri Seshadri | CC BY 2.5 |

## Run it again
See the top of [`tools/evaluate.py`](../tools/evaluate.py). `RUN=third python tools/evaluate.py report` prints the tables from the kept results without using credits.
