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

The [accuracy test](../accuracy/README.md) has been run on the backup word rules and on the AI with the evidence check. The AI gave 20 wrong answers out of 319, and the check kept 19 of them out of the record. It filled in 75% of the stated facts and correctly suggested another 20% for the worker to accept. The notes and the rules came from the same author, so treat this as a best case.

## Not tested yet

- **Notes written by other people**, which will be messier.
- **Hausa and Nigerian Pidgin**, reviewed by fluent speakers.
- **Use by health workers in the field**, and a range of real phones.

When the evidence rules were first tried on two sets of new, deliberately tricky checks, wrong values were filled in for 4 of 29 and then 4 of 26. Those cases were fixed and added to the tests. New wording will find more, which is why a person confirms every visit.
