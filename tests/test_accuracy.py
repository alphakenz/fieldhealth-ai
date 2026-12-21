"""The scorer itself must be right, or its numbers mean nothing."""
import json
import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'accuracy')]
import evidence
import score

BLANK = dict.fromkeys(evidence.FIELDS)


class ScoreTests(unittest.TestCase):
    def judge(self, note, truth, proposal):
        item = {'id': 'x', 'language': 'English', 'style': 'plain', 'note': note, 'answers': {**BLANK, **truth}}
        return score.count(score.judge([item], {'x': {'model': 'm', 'proposal': proposal}}))

    def test_counts_right_wrong_caught_and_suggested_answers(self):
        note = 'Visited HH-014. Five people were present. The family is doing well. The mother and two children ate.'
        c = self.judge(note, {'household_code': 'HH-014', 'people_present': 6, 'follow_up_required': True}, {
            'household_code': {'value': 'HH-014', 'evidence': 'HH-014'},                # right and filled in
            'people_present': {'value': 5, 'evidence': 'Five people were present'},     # wrong and filled in
            'water_source': {'value': 'well', 'evidence': 'The family is doing well'}})  # wrong, kept out
        self.assertEqual((c['stated'], c['given'], c['given_right'], c['filled'], c['filled_right'], c['asked']), (3, 3, 1, 2, 1, 0))

    def test_true_is_not_counted_as_one(self):
        self.assertFalse(score.same(True, 1))

    def test_every_note_has_answers_the_app_can_hold(self):
        notes = json.loads((ROOT / 'accuracy' / 'notes.json').read_text(encoding='utf-8'))
        self.assertGreaterEqual(len(notes), 60)
        self.assertEqual(len({n['id'] for n in notes}), len(notes))
        for note in notes:
            self.assertEqual(set(note['answers']), set(evidence.FIELDS))
            for field, value in note['answers'].items():
                self.assertTrue(value is None or evidence.well_formed(field, value), (note['id'], field))
            if note['answers']['follow_up_type']: self.assertTrue(note['answers']['follow_up_required'])


if __name__ == '__main__':
    unittest.main()
