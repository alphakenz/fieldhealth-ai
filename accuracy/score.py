"""Score FieldHealth AI on made-up notes whose correct answers are known.

    python accuracy/score.py --rules-only     the word rules alone; needs no key
    python accuracy/score.py                  the AI service chosen in the settings

Progress is saved after every note, so a stopped run carries on where it left off.
"""
import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import evidence
import server

FIELD_NAMES = {'household_code': 'Household code', 'households_visited': 'Households visited', 'people_present': 'People present',
               'water_source': 'Water source', 'follow_up_required': 'Follow-up needed', 'follow_up_type': 'Follow-up type'}


def ask(note):
    """Return (model, proposed answers) exactly as the live app would get them."""
    provider = os.environ.get('AI_PROVIDER', 'none')
    if provider == 'gemini': model, content = server.ask_gemini(note)
    elif provider == 'ollama': model, content = server.ollama_model(), server.ask_ollama(note)['message']['content']
    else: sys.exit('Set AI_PROVIDER to gemini or ollama, or use --rules-only.')
    try: proposal = server.parse_model_json(content, provider)
    except RuntimeError: proposal = None
    return model, proposal if isinstance(proposal, dict) else None


def run(notes, rules_only, pause, saved):
    done = json.loads(saved.read_text(encoding='utf-8')) if saved.exists() else {}
    for number, item in enumerate(notes, 1):
        if item['id'] in done: continue
        if rules_only: model, proposal = 'word rules', evidence.read_without_ai(item['note']) or {}
        else:
            try: model, proposal = ask(item['note'])
            except OSError as error:
                print(f"{item['id']}: no answer. {server.explain_ai_failure(error)[1]}", flush=True)
                continue
            if proposal is None: model, proposal = model + ' (unreadable reply)', {}
            time.sleep(pause)
        done[item['id']] = {'model': model, 'proposal': proposal}
        saved.write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding='utf-8')
        if not rules_only: print(f"{number}/{len(notes)} {item['id']} {model}", flush=True)
    return done


def proposed_value(proposal, field):
    item = proposal.get(field)
    value = item.get('value') if isinstance(item, dict) else item
    if field == 'household_code' and isinstance(value, str): value = value.strip().upper()
    return None if value == '' else value


def same(a, b): return type(a) is type(b) and a == b


def judge(notes, done):
    """One row per note and field."""
    rows = []
    for item in notes:
        if item['id'] not in done: continue
        proposal = done[item['id']]['proposal']
        checked = evidence.review(item['note'], proposal)
        for field, truth in item['answers'].items():
            result, proposed = checked[field], proposed_value(proposal, field)
            rows.append({'id': item['id'], 'language': item['language'], 'style': item['style'], 'note': item['note'], 'field': field,
                         'truth': truth, 'proposed': proposed, 'status': result['status'], 'reason': result['reason'],
                         'filled': result['value'] if result['status'] == 'supported' else None,
                         'asked': result['value'] if result['status'] == 'check' else None})
    return rows


def count(rows):
    given = [r for r in rows if r['proposed'] is not None]
    filled = [r for r in rows if r['filled'] is not None]
    asked = [r for r in rows if r['asked'] is not None]
    stated = [r for r in rows if r['truth'] is not None]
    right = lambda group, key: sum(same(r[key], r['truth']) for r in group)
    return {'stated': len(stated), 'given': len(given), 'given_right': right(given, 'proposed'),
            'filled': len(filled), 'filled_right': right(filled, 'filled'), 'asked': len(asked), 'asked_right': right(asked, 'asked')}


def interval(rows, top, bottom, draws=4000):
    """95% interval from resampling whole notes, because answers from one note are related."""
    groups = {}
    for row in rows: groups.setdefault(row['id'], []).append(row)
    parts = [(top(c), bottom(c)) for c in map(count, groups.values())]
    if not sum(b for _, b in parts): return ''
    pick, values = random.Random(2026), []
    for _ in range(draws):
        sample = pick.choices(parts, k=len(parts))
        below = sum(b for _, b in sample)
        if below: values.append(sum(t for t, _ in sample) / below)
    values.sort()
    return f' (95% interval {100 * values[int(.025 * len(values))]:.0f} to {100 * values[int(.975 * len(values)) - 1]:.0f}%)'


def share(top, bottom): return f'{top} of {bottom} ({100 * top / bottom:.0f}%)' if bottom else 'none'


def report(notes, done, rows, rules_only):
    c = count(rows)
    models = {}
    for note in done.values(): models[note['model']] = models.get(note['model'], 0) + 1
    wrong = lambda c: c['filled'] - c['filled_right']
    lines = [f"# Accuracy on made-up notes: {'word rules alone' if rules_only else 'AI with the evidence check'}", '',
             f"{len(done)} of {len(notes)} notes answered. Run on {time.strftime('%d %B %Y')}.", '',
             '| | |', '|---|---|',
             f"| Wrong among answers filled in | {share(wrong(c), c['filled'])}{interval(rows, wrong, lambda c: c['filled'])} |",
             f"| Stated facts filled in correctly | {share(c['filled_right'], c['stated'])}{interval(rows, lambda c: c['filled_right'], lambda c: c['stated'])} |",
             f"| Suggestions the worker must accept, that were right | {share(c['asked_right'], c['asked'])} |"]
    if not rules_only:
        before = c['given'] - c['given_right']
        lines += [f"| Wrong among the AI's answers before the check | {share(before, c['given'])} |",
                  f"| Wrong AI answers the check kept out | {share(before - wrong(c), before)} |",
                  f"| Correct AI answers held back for the worker | {share(c['given_right'] - c['filled_right'], c['given_right'])} |"]
    lines += ['', '**Answered by:** ' + ', '.join(f'{m} ({n} notes)' for m, n in sorted(models.items(), key=lambda x: -x[1]))]
    for title, key, names in (('Language', 'language', None), ('Kind of note', 'style', None), ('Question', 'field', FIELD_NAMES)):
        lines += ['', f'| {title} | Wrong among filled in | Stated facts filled in correctly |', '|---|---|---|']
        for value in dict.fromkeys(r[key] for r in rows):
            g = count([r for r in rows if r[key] == value])
            lines.append(f"| {(names or {}).get(value, value)} | {share(wrong(g), g['filled'])} | {share(g['filled_right'], g['stated'])} |")
    mistakes = [r for r in rows if r['filled'] is not None and not same(r['filled'], r['truth'])]
    lines += ['', '## Every wrong answer that was filled in', '']
    lines += [f"- **{r['id']}**, {FIELD_NAMES[r['field']].lower()}: filled in `{r['filled']}`, should be `{'blank' if r['truth'] is None else r['truth']}`. “{r['note']}”" for r in mistakes] or ['None.']
    lines += ['', '## How to read this', '',
              '- The notes are made up, and were written by the same AI assistant that helped build the app. Real notes will be messier, so real accuracy may be lower.',
              '- The Hausa and Pidgin notes have not been checked by fluent speakers.',
              '- The notes were saved before the first scoring run. If the rules are changed because of these results, the same notes no longer give a fair score.', '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--rules-only', action='store_true')
    parser.add_argument('--pause', type=float, default=5, help='seconds between requests, to stay inside free limits')
    options = parser.parse_args()
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8')
    notes = json.loads((HERE / 'notes.json').read_text(encoding='utf-8'))
    name = 'rules' if options.rules_only else 'ai'
    saved = HERE / f'answers-{name}.json'
    if options.rules_only: saved.unlink(missing_ok=True)
    done = run(notes, options.rules_only, options.pause, saved)
    if not done: sys.exit('No notes were answered.')
    text = report(notes, done, judge(notes, done), options.rules_only)
    (HERE / f'results-{name}.md').write_text(text, encoding='utf-8')
    print('\n' + text)


if __name__ == '__main__':
    main()
