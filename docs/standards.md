# How this fits with survey and health data standards

FieldHealth AI is for routine household visits. It is **not** a replacement for a national survey such as the Demographic and Health Survey (DHS), where interviewers read fixed questions to a scientifically chosen sample, or for DHIS2, the system many health ministries use for routine data. It aims to be the step before them: turning a worker's words into checked data.

## What follows a standard

**Main source of drinking water** uses the answer groups and codes from the [WHO/UNICEF JMP core questions, 2018 update](https://washdata.org/sites/default/files/documents/reports/2019-03/JMP-2018-core-questions-for-household-surveys.pdf). Where the source alone is not enough, such as a well, the app asks one more optional question. The export gives the JMP code and whether JMP counts the source as "improved".

DHS files use slightly different codes for the same groups. For example, a public tap is 14 in JMP and 13 in the [DHS recode](https://dhsprogram.com/data/Guide-to-DHS-Statistics/Household_Drinking_Water.htm). Convert the codes before combining data.

The AI does not fill in the extra water question. It also reads a note for the water a household *uses*, so the worker must check that this is their main *drinking* water.

## Your own questions

Edit [`questions.json`](../questions.json), or set `QUESTIONS_FILE` to another file. Each question has an `id`, a `label` and a `type`: `choice`, `yes_no`, `number` or `text`. The questions work offline, are optional, and appear in the export as `q_` followed by the id. Workers answer them by hand; the AI does not. The two included are samples, not standard survey questions. Delete the file to remove them.

## The export

**Reports** offers a CSV of confirmed visits and a data guide that explains every column and code. `answers_from_note` shows which answers came from the note.

## What is missing

- A household member list, sampling, interviewer IDs, recorded consent and skip rules
- A connection to DHIS2
- Individual logins, encryption and a data protection assessment, all needed before any real data is collected
