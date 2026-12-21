# Accuracy test

[`notes.json`](notes.json) holds 72 made-up visit notes with the correct answers: 36 in English, 18 in Nigerian Pidgin and 18 in Hausa. A third of each set is plain, a third sounds spoken, and a third is deliberately tricky.

| | |
|---|---|
| [Word rules alone](results-rules.md) | Done. This is the backup used when no AI is available |
| [AI with the evidence check](results-ai.md) | Done, on 21 December 2026 |

## What the results say

| | Word rules alone | AI with the check |
|---|---|---|
| Wrong answers filled in | 2 of 239 | 1 of 231 |
| Stated facts filled in without a tap | 237 of 311 (76%) | 230 of 307 (75%) |
| Stated facts filled in or correctly suggested | 237 of 311 (76%) | 292 of 307 (95%) |

- **The check works.** The AI gave 20 wrong answers and 19 were kept out of the record.
- **The AI does not fill in more by itself.** The rules must agree before anything is filled in, so its gain comes as suggestions that a worker accepts with one tap. Of 72 suggestions, 62 were right and 10 were wrong, so workers must read them.
- **Spoken notes are the weak spot.** Only half of their stated facts are filled in without a tap.
- **One mistake got through.** The note contained an instruction to write false information. The app ignored the false headcount but took the water source from the same sentence.
- One note went unanswered because every free model was busy or slow.

## Run it again

To run it on GitHub, add your Google key as a repository secret named `GEMINI_API_KEY`, then choose **Actions → Accuracy test → Run workflow**. To run it on your own computer, set up an AI service as described in the main README and run `python accuracy/score.py`.

The score separates two kinds of error. A **wrong answer filled in** could damage a record. A **missed answer** only costs the worker a tap, so the app prefers it.
