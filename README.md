# FieldHealth AI

![FieldHealth AI: less time typing, more time caring](docs/image.png)

Community health workers often write visit notes where the internet is unreliable, then type them up again as records. FieldHealth AI lets a worker speak or type a short note, turns it into a draft record, and shows **which of the worker's own words each answer came from**, so mistakes are easy to catch.

**[Try the live demo](https://fieldhealth-ai.onrender.com)**. Use made-up households only. If nobody has used it recently, it takes about a minute to wake up.

> This is a prototype for administrative records. It uses fictional data, does not diagnose or give health advice, and is not ready for real patient information.

![The four main screens: Today, Note, Check and Confirm](docs/screens.png)

## How it works

1. **Note.** The worker speaks or types what they saw. The note is saved on the device first, with or without internet.
2. **Check.** The AI suggests answers and must quote the note for each one. The app checks every quote, highlights it, and leaves unsupported answers blank.
3. **Confirm.** Nothing counts as a record until a person confirms it.

Try this note:

> Visited HH-053. Five people were at home. The borehole is broken, so they fetch water from a stream. Please come back next week.

## Why not trust the AI?

A confident wrong answer does more harm than a blank. Each answer falls into one of four groups:

| Result | When | What happens |
|---|---|---|
| Found | The quote is in the note and the rules agree | Filled in, with the words shown |
| Please check | The quote is real, but its meaning is unclear | The worker accepts it or not |
| Left blank | The quote is invented, or the note says otherwise | Not filled in |
| Not found | The note does not say | Left for the worker |

The rules are in [`evidence.py`](evidence.py). On [72 made-up notes](accuracy/README.md), 20 of the AI's 319 answers were wrong; the check kept 19 of them out of the record. That is a best case, since the notes and rules came from the same author. [What has been tested](docs/testing.md) says what is known and what is not.

## Data others can use

Water sources use international WHO/UNICEF codes, each organisation can add its own questions, and the export comes with a guide to every column. [Standards](docs/standards.md) explains what fits and what does not.

## Under the hood

| Part | What it does |
|---|---|
| `public/` | The web app, in plain JavaScript. Works offline using a service worker and IndexedDB |
| `server.py` | The API, sync and AI services, using only Python's standard library and SQLite |
| `evidence.py` | Checks each AI answer against the note |
| `questions.json` | An organisation's own questions |
| `tests/` | Rule, server and real-browser tests |
| `accuracy/` | Made-up notes with known answers, and a script that scores the app |

- **AI models:** Gemma 4, an open model, comes first. If it is busy, the app tries backup models from Google's free tier, which are not open. If none answers, simple word rules stand in and the screen says so. Gemma can also run on your own computer with Ollama.
- **Sync:** each record has a revision number. Repeated requests are safe, and conflicting edits are shown side by side for the worker to choose.
- **Public demo:** each browser gets its own workspace, identified by a random ID, and AI use is capped each day. This suits fictional data, not real records.

## Run it yourself

You need Python 3.11 or newer and nothing else.

```bash
git clone https://github.com/alphakenz/fieldhealth-ai.git
cd fieldhealth-ai
PUBLIC_DEMO=true python server.py
```

In Windows PowerShell, use `$env:PUBLIC_DEMO="true"; python server.py`. Then open http://localhost:8000. Without an AI service, you can still fill in visits by hand.

### Add an AI service

| Service | Settings |
|---|---|
| Google AI Studio (free tier) | `AI_PROVIDER=gemini` and `GEMINI_API_KEY` from [AI Studio](https://aistudio.google.com/apikey) |
| Ollama, on your own computer | `AI_PROVIDER=ollama` and `OLLAMA_MODEL=gemma3:4b`, or `gemma3:1b` with 8 GB of memory |
| Backboard | `AI_PROVIDER=backboard`, `BACKBOARD_API_KEY`, `BACKBOARD_PROVIDER` and `BACKBOARD_MODEL` |

On its free tier, Google may use what is sent to improve its products. Never commit a key.

<details>
<summary>All settings</summary>

| Setting | Default | Purpose |
|---|---|---|
| `PUBLIC_DEMO` | off | Open to anyone, with a separate workspace per browser |
| `APP_TOKEN` | none | The shared access code for a private team |
| `QUESTIONS_FILE` | `questions.json` | An organisation's own questions |
| `DB_PATH` | `data/fieldhealth.db` | Where synced records are kept |
| `GEMINI_MODEL` | `gemma-4-26b-a4b-it` | First model to try |
| `GEMINI_BACKUP_MODELS` | see `server.py` | Models to try next, separated by commas |
| `GEMINI_TIMEOUT`, `OLLAMA_TIMEOUT` | 10, 300 | Seconds to wait for an answer |
| `AI_DAILY_LIMIT`, `AI_VISITOR_DAILY_LIMIT` | 200, 20 | Daily AI requests in the public demo |

</details>

### Put it online

In Render, choose **New → Blueprint**, select your copy of this repository, and add `GEMINI_API_KEY` when asked. The free plan sleeps when idle and then loses the server's copy of records; each visitor's device keeps its own. Lasting storage needs a paid plan with a disk.

## Tests

```bash
python -m unittest discover -s tests
```

The browser tests are skipped unless Playwright is installed: `pip install playwright && playwright install chromium`.

## What's next

- Do better on spoken notes, where only half the stated facts are filled in without a tap, and score it on new notes written by someone else
- Try it with health workers, using fictional data
- Before any real use: individual logins, encrypted storage, and a privacy review
- Send confirmed visits to a DHIS2 test system

## Credits

Built by [Kenneth Apeh](https://github.com/alphakenz) with the help of AI coding tools. The first version was made for a hackathon in October 2026; the [original plan](docs/original-plan/README.md) is kept for reference.

Code is under the [MIT licence](LICENSE). The Atkinson Hyperlegible Next font is under the [SIL Open Font License](public/fonts/LICENSE.txt).
