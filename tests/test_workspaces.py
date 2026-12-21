"""Public demo visitors must not be able to see, change or delete each other's records."""
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server

ALICE = '11111111-1111-4111-8111-111111111111'
BOB = '22222222-2222-4222-8222-222222222222'
VISIT = {'id': '195a2e17-966e-4a31-b8e5-e1a92ce836ec', 'household_code': 'HH-014', 'households_visited': 1,
         'people_present': 5, 'water_source': 'borehole', 'follow_up_required': False, 'follow_up_type': None,
         'community': 'Fictional Kuje', 'note': 'Five people present.', 'visit_date': '2026-10-09',
         'activity': 'household_visit', 'status': 'confirmed', 'follow_up_status': 'open', 'server_revision': 0}


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        server.DB_PATH = self.tmp.name + '/visits.db'
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def call(self, method, path, workspace=None, body=None, token=None):
        headers = {'Content-Type': 'application/json'}
        if workspace: headers['X-Workspace'] = workspace
        if token: headers['Authorization'] = 'Bearer ' + token
        request = Request(f'http://127.0.0.1:{self.httpd.server_port}{path}', method=method, headers=headers,
                          data=json.dumps(body).encode() if body else None)
        try:
            with urlopen(request, timeout=5) as response: return response.status, json.load(response)
        except HTTPError as error:
            with error: return error.code, json.load(error)

    @patch.dict(os.environ, {'PUBLIC_DEMO': 'true'})
    def test_visitors_cannot_read_or_delete_each_others_records(self):
        self.assertEqual(self.call('POST', '/api/visits', ALICE, VISIT)[0], 200)
        self.assertEqual(self.call('GET', '/api/visits', BOB)[1]['visits'], [])
        self.assertEqual(self.call('DELETE', f"/api/visits/{VISIT['id']}", BOB)[0], 404)
        self.assertEqual(len(self.call('GET', '/api/visits', ALICE)[1]['visits']), 1)

    @patch.dict(os.environ, {'PUBLIC_DEMO': 'true'})
    def test_same_record_id_does_not_overwrite_or_leak_another_workspace(self):
        self.call('POST', '/api/visits', ALICE, VISIT)
        status, body = self.call('POST', '/api/visits', BOB, {**VISIT, 'people_present': 9})
        self.assertEqual((status, body['visit']['people_present']), (200, 9))
        self.assertEqual(self.call('GET', '/api/visits', ALICE)[1]['visits'][0]['people_present'], 5)

    @patch.dict(os.environ, {'PUBLIC_DEMO': 'true'})
    def test_public_demo_requires_a_valid_workspace(self):
        self.assertEqual(self.call('GET', '/api/visits')[0], 400)
        self.assertEqual(self.call('GET', '/api/visits', 'team')[0], 400)

    @patch.dict(os.environ, {'PUBLIC_DEMO': 'false', 'APP_TOKEN': 'secret'})
    def test_private_team_shares_one_workspace_behind_the_access_code(self):
        self.assertEqual(self.call('GET', '/api/visits', ALICE)[0], 401)
        self.assertEqual(self.call('POST', '/api/visits', ALICE, VISIT, 'secret')[0], 200)
        self.assertEqual(len(self.call('GET', '/api/visits', BOB, token='secret')[1]['visits']), 1)

    @patch.dict(os.environ, {'PUBLIC_DEMO': 'true', 'AI_PROVIDER': 'ollama', 'AI_VISITOR_DAILY_LIMIT': '1'})
    def test_public_demo_stops_calling_the_ai_at_the_limit(self):
        body = {'note': 'Visited HH-014.', 'synthetic_data_confirmed': True}
        with patch.object(server, 'ai_limit', server.DailyLimit()), patch('server.post_json', return_value={'message': {'content': '{}'}}) as model:
            self.assertEqual([self.call('POST', '/api/extract', ALICE, body)[0] for _ in range(2)], [200, 429])
            self.assertEqual(model.call_count, 1)

    def test_existing_database_is_upgraded_without_losing_records(self):
        with sqlite3.connect(server.DB_PATH) as db:
            db.execute('CREATE TABLE visits (id TEXT PRIMARY KEY, revision INTEGER NOT NULL, payload TEXT NOT NULL)')
            db.execute('INSERT INTO visits VALUES(?,?,?)', (VISIT['id'], 1, json.dumps(VISIT)))
        db.close()
        self.assertEqual([v['id'] for v in server.all_visits()], [VISIT['id']])
        self.assertEqual([v['id'] for v in server.all_visits()], [VISIT['id']])

    def test_water_details_must_belong_to_the_water_source(self):
        self.assertEqual(server.save_visit({**VISIT, 'water_source': 'well', 'water_detail': '31'})['water_detail'], '31')
        for source, detail in (('borehole', '31'), ('well', '11'), ('well', '99')):
            with self.subTest(source=source, detail=detail), self.assertRaises(ValueError):
                server.validate_visit({**VISIT, 'water_source': source, 'water_detail': detail})

    def test_extra_answers_are_checked_for_shape_but_survive_changed_questions(self):
        server.validate_visit({**VISIT, 'extra': {'a_question_since_removed': 'yes', 'rooms': 3}})
        for bad in (['x'], {'Bad Name': 1}, {'long': 'x' * 501}, {'nested': {'a': 1}}, {f'q{i}': 1 for i in range(51)}):
            with self.assertRaises(ValueError): server.validate_visit({**VISIT, 'extra': bad})

    def test_question_file_is_loaded_and_a_broken_one_is_ignored(self):
        path = Path(self.tmp.name) / 'q.json'
        with patch.dict(os.environ, {'QUESTIONS_FILE': str(path)}), patch('builtins.print') as printed:
            self.assertEqual(server.load_questions()['questions'], [])
            path.write_text(json.dumps({'questions': [{'id': 'rooms', 'label': 'Rooms?', 'type': 'number'}]}), encoding='utf-8')
            self.assertEqual(self.call('GET', '/api/questions')[1]['questions'][0]['id'], 'rooms')
            for broken in ('{', '{"questions": [{"id": "a", "label": "A", "type": "choice"}]}', '{"questions": [{"id": "Bad id", "label": "A", "type": "text"}]}', '[]'):
                path.write_text(broken, encoding='utf-8')
                self.assertEqual(server.load_questions()['questions'], [])
            self.assertEqual(printed.call_count, 4)

    def test_incomplete_draft_can_sync_but_cannot_be_confirmed(self):
        blank = {**VISIT, 'household_code': None, 'water_source': None, 'follow_up_required': None}
        self.assertEqual(server.save_visit({**blank, 'status': 'draft'})['status'], 'draft')
        with self.assertRaises(ValueError): server.save_visit({**blank, 'server_revision': 1})


if __name__ == '__main__':
    unittest.main()
