# FieldHealth AI

![FieldHealth AI banner](docs/image.png)

**Less time typing. More time caring.**

FieldHealth AI is a mobile-friendly community outreach workspace. A worker can record a fictional household visit outside, save it without connectivity, review a structured AI draft when the model service is reachable, and confirm the visit for supervisor reporting.

The workflow includes offline drafts, required-field checks, a visit register, administrative follow-ups, a dashboard, and CSV export. The model organizes observations; the worker checks the result. This prototype handles administrative field reporting rather than diagnosis or treatment.


## Run locally

Python 3.11 or newer is the only application runtime dependency.

```bash
cd fieldhealth-ai
export APP_TOKEN='choose-a-long-random-team-key'
python server.py
```

Open http://localhost:8000. In private mode, use **Settings → Team access code** to enter the code configured for the server. For the hackathon's public demo, set `PUBLIC_DEMO=true`; everyone can use sync and inference without entering a code. The app starts with five fictional examples so judges can explore the dashboard immediately. The browser must open the app online once before offline reload works.

## Enable genuine AI extraction

The preferred path is genuine model extraction. The model must quote the words behind each answer, and the server checks every answer against the note (see below). If the AI is unavailable or its reply cannot be read, simple word rules are used instead, and the screen says so. If inference is unconfigured, the interface reports that and keeps manual capture available.

### Gemma 4 through Google AI Studio (free tier)

```bash
export AI_PROVIDER=gemini
export GEMINI_API_KEY='your-key'
export GEMINI_MODEL=gemma-4-26b-a4b-it   # the default
# Tried in order when the first is busy. The Gemini ones are not open models.
export GEMINI_BACKUP_MODELS=gemma-4-31b-it,gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.6-flash,gemini-3.8-flash
python server.py
```

On the free tier Google may use what is sent to improve its products, so this is for made-up notes only.

### Local open-weight Gemma through Ollama

Install Ollama, review Gemma's model terms, and download the model:

```bash
ollama pull gemma3:1b
export AI_PROVIDER=ollama
export OLLAMA_MODEL=gemma3:1b
export APP_TOKEN='choose-a-long-random-team-key'
python server.py
```

Without a graphics card, the first answer can take several minutes while the model loads. The server loads it at startup and says when it is ready. On a computer with 8 GB of memory, use `gemma3:1b`. `OLLAMA_TIMEOUT` sets how long to wait, in seconds (default 300).

Ollama must be reachable from the **server**, not merely from the phone. This enables local inference when the phone can reach that computer; it does not provide on-phone offline inference. Model download requires internet access. Record the exact model tag and digest from `ollama list` for submission evidence.

### Backboard using your credit

```bash
export AI_PROVIDER=backboard
export BACKBOARD_API_KEY='your-key'
export BACKBOARD_PROVIDER='provider-from-your-model-catalog'
export BACKBOARD_MODEL='exact-verified-open-weight-model-id'
export APP_TOKEN='choose-a-long-random-team-key'
python server.py
```

Select an available open-weight model in your Backboard account and verify its license and eligibility. The app deliberately requires an explicit model and provider rather than using Backboard's default model. It sends JSON requests to `/api/threads/messages` with memory and web search off, and validates returned fields independently. Backboard may retain request histories; memory off is not a deletion or no-retention guarantee.

Example synthetic note:

> Visited HH-014. Five people were present. Main water source was not recorded. The household requested a follow-up health education visit.

Expected administrative facts: HH-014, five present, unknown water source, follow-up requested, health education. Review every output. Fill in the water source manually only after obtaining that information. Confirmation requires complete fields.

## Implemented workflow

- IndexedDB stores drafts, confirmed visits, AI assessments, and pending sync records.
- Service worker caches the interface for offline reload after first use.
- A visit has three steps: **Note** (speak or type), **Check** (correct the answers and fill the gaps) and **Confirm**. A draft is saved at each step.
- The words behind each answer are highlighted in the worker's note.
- Household count and people-present count are separate fields, so “five households” is never confused with “five people.”
- Every AI answer is checked against the note: **found** (filled in), **please check** (the worker decides), **left blank** (the note does not support it) or **not found**. The rules are in `evidence.py`.
- AI requests in the public demo are capped per day (`AI_DAILY_LIMIT`, `AI_VISITOR_DAILY_LIMIT`).
- AI proposals remain editable and separate from the original observation.
- Confirmed records contribute to reporting; drafts are excluded from report exports.
- UUIDs and revision checks provide idempotent retries and explicit conflict resolution. Duplicate household/date visits are blocked, and saved visits can be deleted.
- Supervisor dashboard shows real local counts and follow-up status.
- CSV export contains confirmed visits only and neutralises spreadsheet formulas.
- Built-in examples stay on the device: they never sync, and leave the totals once you add a visit.
- A problem with one visit is reported by name and does not stop the others from syncing.
- In the public demo, each browser gets its own private workspace, so visitors cannot see or delete each other's records.
- In private mode, shared team-key protection covers API records and inference. Key is kept in tab session storage; provider keys remain server-side.

## Put the demo online for free

1. Create an API key at [Google AI Studio](https://aistudio.google.com/apikey). Keep it out of the code and out of GitHub.
2. In Render, choose **New → Blueprint** and select this repository. `render.yaml` sets everything up on the free plan.
3. Paste the key into `GEMINI_API_KEY` when Render asks for it.

Free services sleep after 15 minutes without visitors, so the first visit then takes about a minute. The server's copy of the records is lost when it sleeps, but each visitor's own device keeps theirs. Use a paid plan with a disk for lasting storage.

## Tests

```bash
python -m unittest discover -s tests -v
```

The browser tests run the worker's flow in a real browser and are skipped unless Playwright is installed (`pip install playwright && playwright install chromium`).

Tests cover workspace separation, idempotent sync, conflict detection, confirmation requirements, duplicate protection, deletion, strict extraction validation, and adapter payloads. Model adapter tests use mocked provider responses and do **not** prove model accuracy or live API connectivity.

## Architecture and boundaries

This MVP uses a lightweight JavaScript interface and Python standard-library service instead of the previously proposed Next.js / FastAPI stack. SQLite on a persistent disk replaces PostgreSQL for this single-instance demo. It keeps setup small and the server and interface on one origin.

In private mode the prototype has one shared team workspace, not individual worker accounts, roles, or organization isolation. A public demo workspace is protected only by a random ID held in the browser, which is suitable for fictional data, not real records. It is for fictional data only. Browser data is not encrypted by the application and may be cleared by device settings. Identifier checks block obvious Nigerian phone numbers and email addresses; they are not comprehensive de-identification. Do not put real household or patient data in the notes.

It does not diagnose, prescribe, integrate with DHIS2, provide on-device inference, implement background closed-app sync, or claim production clinical readiness. The evidence rules reduce wrong values but cannot catch every one: unusual wording can still mislead them, and their Hausa and Pidgin vocabulary is small and has not been reviewed by fluent speakers. The worker's review remains essential. AI accuracy, provider eligibility, live deployment, and multi-device field performance require real verification before submission.

See the [documentation guide](docs/About.md), [submission write-up](docs/submission.md), and [verification record](docs/verification.md).

## Primary references

- Backboard message API: https://docs.backboard.io/concepts/messages
- Ollama structured outputs: https://docs.ollama.com/capabilities/structured-outputs
- Gemma model: https://ollama.com/library/gemma3
- Render persistent disks: https://render.com/docs/disks
- Render Blueprint: https://render.com/docs/blueprint-spec

Code is MIT licensed. The Atkinson Hyperlegible Next font is under the SIL Open Font License (`public/fonts/LICENSE.txt`). Model weights and external services retain their own licenses and terms.
