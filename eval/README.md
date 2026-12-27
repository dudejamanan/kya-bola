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
