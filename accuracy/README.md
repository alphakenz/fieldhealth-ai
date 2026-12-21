# Accuracy test

[`notes.json`](notes.json) holds 72 made-up visit notes with the correct answers: 36 in English, 18 in Nigerian Pidgin and 18 in Hausa. A third of each set is plain, a third sounds spoken, and a third is deliberately tricky.

| | |
|---|---|
| [Word rules alone](results-rules.md) | Done. This is the backup used when no AI is available |
| AI with the evidence check | Not run yet |

To run it on GitHub, add your Google key as a repository secret named `GEMINI_API_KEY`, then choose **Actions → Accuracy test → Run workflow**. To run it on your own computer, set up an AI service as described in the main README and run `python accuracy/score.py`.

The score separates two kinds of error. A **wrong answer filled in** could damage a record. A **missed answer** only costs the worker a tap, so the app prefers it.
