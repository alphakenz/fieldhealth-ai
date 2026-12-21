# What has been tested

## Checked by automated tests

Every push runs the full set.

- **Evidence rules:** difficult wording that must never be filled in ("the family is doing well" is not a water source), plain wording that should be, invented quotes, and wrong types.
- **AI services:** busy, slow, missing or misconfigured models, switching to a backup model, and the word rules that stand in when none is available. These use stand-in replies, not a real model.
- **Records:** repeated syncs, conflicting edits, duplicates, deletion, separate demo workspaces, and database upgrades.
- **The worker's flow in a real browser:** the three steps, recording a visit offline, drafts surviving a closed app, CSV export, and a 320-pixel-wide screen.

## Checked by hand

- 21 December 2026: the public demo read one made-up note with a live model (Gemini 3.5 Flash-Lite, because both Gemma 4 models were busy). The five details stated in the note were filled in correctly. The model also guessed a follow-up type that the note did not give; the app asked the worker instead of filling it in.

## Scored on 72 made-up notes

The [accuracy test](../accuracy/README.md) has been run on the backup word rules alone. They filled in 239 answers, 2 of them wrong, and found 76% of the facts stated in the notes. The notes and the rules came from the same author, so treat this as a best case.

## Not tested yet

- **The AI's accuracy across many notes.** The same test is ready to run on it.
- **Hausa and Nigerian Pidgin**, reviewed by fluent speakers.
- **Use by health workers in the field**, and a range of real phones.

When the evidence rules were first tried on two sets of new, deliberately tricky checks, wrong values were filled in for 4 of 29 and then 4 of 26. Those cases were fixed and added to the tests. New wording will find more, which is why a person confirms every visit.
