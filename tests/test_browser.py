"""Real-browser checks of the field worker's flow. Skipped unless Playwright is installed.

Setup: pip install playwright && playwright install chromium
"""
import csv
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

PUT = """async (r) => { const db = await openDb(); await new Promise((ok, no) => {
  const q = db.transaction('visits', 'readwrite').objectStore('visits').put(r); q.onsuccess = ok; q.onerror = no; }); }"""


@unittest.skipUnless(sync_playwright, 'Playwright is not installed')
class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.play = sync_playwright().start()
        cls.browser = cls.play.chromium.launch(executable_path=os.environ.get('CHROME_PATH') or None)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.play.stop()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        server.DB_PATH = self.tmp.name + '/visits.db'
        self.env = patch.dict(os.environ, {'PUBLIC_DEMO': 'true', 'AI_PROVIDER': 'none'})
        self.env.start()
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f'http://localhost:{self.httpd.server_port}/'
        self.page = self.open()

    def tearDown(self):
        for context in self.browser.contexts: context.close()
        self.httpd.shutdown()
        self.httpd.server_close()
        self.env.stop()
        self.tmp.cleanup()

    def open(self):
        page = self.browser.new_context(viewport={'width': 390, 'height': 844}).new_page()
        self.load(page)
        return page

    def load(self, page):
        page.goto(self.url)
        page.locator('#connection', has_text='All synced').or_(page.locator('#connection', has_text='Online')).wait_for()

    def sync(self, page=None):
        page = page or self.page
        page.evaluate('syncRecords()')
        return page.locator('#notice').text_content()

    def start(self, note, page=None):
        page = page or self.page
        page.evaluate("setRoute('dashboard')")
        page.locator('[data-action="new-visit"]').click()
        page.locator('#note').fill(note)

    def fill(self, code='HH-014', follow_up='false', note='Five people were present.', page=None):
        page = page or self.page
        self.start(note, page)
        page.locator('[data-action="fill-myself"]').click()
        page.locator('[name=household_code]').fill(code)
        page.locator('[name=households_visited]').fill('1')
        page.locator('[name=people_present]').fill('5')
        page.locator('[name=water_source][value=borehole]').check(force=True)
        if follow_up is not None: page.locator(f'[name=follow_up_required][value={follow_up}]').check(force=True)

    def confirm(self, page=None):
        page = page or self.page
        page.locator('[data-action="to-confirm"]').click()
        page.locator('[data-action="confirm-visit"]').click()
        page.locator('.done').wait_for()

    def finish_later(self):
        self.page.locator('[data-action="finish-later"]').click()
        self.page.locator('.start').wait_for()

    def record(self, code):
        return next(r for r in self.records() if r['household_code'] == code)

    def records(self, page=None):
        return (page or self.page).evaluate('localGetAll()')

    def export(self, action='export-csv'):
        self.page.evaluate("setRoute('reports')")
        with self.page.expect_download() as download:
            self.page.locator(f'[data-action="{action}"]').first.click()
        return list(csv.DictReader(io.StringIO(Path(download.value.path()).read_text(encoding='utf-8-sig'))))

    def test_first_sync_succeeds_and_examples_stay_on_the_device(self):
        self.assertEqual(self.page.locator('#pending').text_content(), '')
        self.assertIn('synced', self.sync().lower())
        self.assertEqual(self.page.evaluate("api('/api/visits')")['visits'], [])

    def test_examples_from_the_previous_version_are_replaced(self):
        self.page.evaluate(PUT, {'id': 'demo-001', 'household_code': 'HH-DEMO-001', 'status': 'confirmed', 'synced': False})
        self.load(self.page)
        self.assertEqual(len(self.records()), 5)
        self.assertIn('synced', self.sync().lower())

    def test_one_bad_record_does_not_block_the_others(self):
        self.fill('HH-001')
        self.confirm()
        self.page.evaluate(PUT, {'id': 'not-a-uuid', 'household_code': 'HH-BAD', 'status': 'draft', 'synced': False, 'updated_at': '2099-01-01T00:00:00Z'})
        self.page.evaluate('localGetAll().then((r) => { state.records = r; })')
        notice = self.sync()
        self.assertIn('HH-BAD', notice)
        self.assertNotIn('hexadecimal', notice)
        self.assertTrue(self.record('HH-001')['synced'])
        self.assertFalse(self.record('HH-BAD')['synced'])

    def test_unanswered_follow_up_stays_unanswered_and_blocks_confirmation(self):
        self.fill(follow_up=None)
        self.page.locator('[data-action="to-confirm"]').click()
        self.assertIn('Say whether someone should come back', self.page.locator('#source-follow_up_required').inner_text())
        self.finish_later()
        record = self.record('HH-014')
        self.assertEqual((record['status'], record['follow_up_required']), ('draft', None))

    def test_a_follow_up_needs_a_reason(self):
        self.fill(follow_up='true')
        self.page.locator('[data-action="to-confirm"]').click()
        self.assertIn('what the follow-up is for', self.page.locator('#source-follow_up_type').inner_text())
        self.page.locator('[name=follow_up_type][value=other]').check(force=True)
        self.confirm()
        self.assertEqual(self.record('HH-014')['follow_up_type'], 'other')

    def test_draft_with_missing_answers_can_sync(self):
        self.start('Nobody was home.')
        self.page.locator('[data-action="fill-myself"]').click()
        self.finish_later()
        self.assertIn('synced', self.sync().lower())
        self.assertEqual(len(self.page.evaluate("api('/api/visits')")['visits']), 1)

    def test_export_has_only_confirmed_real_visits_and_neutralises_formulas(self):
        self.fill('HH-001', note='=HYPERLINK("http://example.test","open")')
        self.confirm()
        self.fill('HH-002', follow_up=None)
        self.finish_later()
        rows = self.export()
        self.assertEqual([r['household_code'] for r in rows], ['HH-001'])
        self.assertTrue(rows[0]['note'].startswith("'="))

    def test_two_visitors_do_not_see_each_others_visits(self):
        self.fill('HH-001')
        self.confirm()
        self.sync()
        other = self.open()
        self.assertIn('synced', self.sync(other).lower())
        self.assertNotIn('HH-001', [r['household_code'] for r in self.records(other)])

    def test_conflicting_edit_keeps_both_copies_until_the_worker_chooses(self):
        self.fill('HH-001')
        self.confirm()
        self.sync()
        self.page.evaluate("""async () => { const r = state.records.find((x) => x.household_code === 'HH-001');
          await api('/api/visits', { method: 'POST', body: JSON.stringify({ ...r, follow_up_type: null, people_present: 8 }) });
          await localPut({ ...r, people_present: 3, synced: false }); state.records = await localGetAll(); }""")
        self.sync()
        self.assertEqual(self.record('HH-001')['people_present'], 3)
        self.page.evaluate("setRoute('records')")
        self.assertIn('People present\t3\t8', self.page.locator('.conflict table').inner_text())
        self.page.locator('[data-action="keep-local-conflict"]').click()
        self.page.locator('.conflict').wait_for(state='detached')
        self.assertIn('synced', self.sync().lower())
        self.assertEqual(self.page.evaluate("api('/api/visits')")['visits'][0]['people_present'], 3)

    def test_a_note_survives_the_app_closing_mid_visit(self):
        self.start('Visited HH-077.')
        self.page.locator('[data-action="fill-myself"]').click()
        self.page.locator('#visit-form').wait_for()
        self.load(self.page)
        self.assertIn('Visited HH-077.', [r['note'] for r in self.records()])

    def test_a_whole_visit_can_be_recorded_offline(self):
        self.page.evaluate("navigator.serviceWorker.ready.then(() => true)")
        self.page.reload()
        self.page.locator('.start').wait_for()
        self.page.context.set_offline(True)
        self.page.reload()
        self.page.locator('.start').wait_for()
        self.fill('HH-009')
        self.confirm()
        self.page.context.set_offline(False)
        self.assertEqual(self.record('HH-009')['status'], 'confirmed')

    def test_editing_a_confirmed_visit_changes_nothing_until_saved(self):
        self.fill('HH-001')
        self.confirm()
        self.page.evaluate("setRoute('records')")
        self.page.locator('.row', has_text='HH-001').click()
        self.page.locator('[data-action="edit-details"]').click()
        self.page.locator('[name=people_present]').fill('6')
        self.assertEqual(self.record('HH-001')['people_present'], 5)
        self.page.locator('[data-action="to-confirm"]').click()
        self.page.locator('[data-action="confirm-visit"]').click()
        self.page.locator('.rows').first.wait_for()
        self.assertEqual(self.record('HH-001')['people_present'], 6)

    def test_a_visit_can_still_be_changed_after_the_free_server_loses_its_copy(self):
        self.fill('HH-001')
        self.confirm()
        self.sync()
        Path(server.DB_PATH).unlink()
        for extra in ('-wal', '-shm'): Path(server.DB_PATH + extra).unlink(missing_ok=True)
        self.page.evaluate("""async () => { const r = state.records.find((x) => x.household_code === 'HH-001');
          await localPut({ ...r, people_present: 7, synced: false }); state.records = await localGetAll(); }""")
        self.assertIn('synced', self.sync().lower())
        self.assertEqual(self.page.evaluate("api('/api/visits')")['visits'][0]['people_present'], 7)

    def test_app_and_server_agree_on_the_international_water_codes(self):
        codes = self.page.evaluate('Object.fromEntries(Object.entries(WATER_DETAILS).map(([k, v]) => [k, Object.keys(v.options).sort()]))')
        self.assertEqual(codes, {k: sorted(v) for k, v in server.WATER_DETAIL.items()})

    def test_water_detail_is_asked_only_when_needed_and_exported_as_a_code(self):
        self.fill('HH-061')
        self.assertEqual(self.page.locator('[name=water_detail]').count(), 0)          # a borehole needs no more detail
        self.page.locator('[name=water_source][value=well]').check(force=True)
        self.page.locator('[name=water_detail][value="32"]').check(force=True)
        self.page.locator('[name=water_source][value=tap]').check(force=True)           # changing the source clears the detail
        self.assertEqual(self.page.evaluate('state.current.water_detail'), '')
        self.page.locator('[name=water_source][value=well]').check(force=True)
        self.page.locator('[name=water_detail][value="32"]').check(force=True)
        self.confirm()
        self.fill('HH-062')
        self.confirm()
        self.fill('HH-063')
        self.page.locator('[name=water_source][value=well]').check(force=True)
        self.confirm()
        self.assertIn('synced', self.sync().lower())
        rows = {r['household_code']: (r['water_source_code'], r['water_source_improved']) for r in self.export()}
        self.assertEqual(rows, {'HH-061': ('32', 'no'), 'HH-062': ('21', 'yes'), 'HH-063': ('', 'unknown')})

    def test_an_organisations_own_questions_work_offline_and_reach_the_export(self):
        self.page.evaluate("navigator.serviceWorker.ready.then(() => true)")
        self.page.reload()
        self.page.locator('.start').wait_for()
        self.page.context.set_offline(True)
        self.page.reload()
        self.page.locator('.start').wait_for()
        self.fill('HH-064')
        self.page.locator('.extra summary').click()
        self.page.locator('[name="extra.slept_under_net"][value=yes]').check(force=True)
        self.page.locator('[data-action="to-confirm"]').click()
        self.assertIn('mosquito net', self.page.locator('.receipt').inner_text())
        self.page.locator('[data-action="confirm-visit"]').click()
        self.page.locator('.done').wait_for()
        self.page.context.set_offline(False)
        self.assertIn('synced', self.sync().lower())
        row = self.export()[0]
        self.assertEqual((row['q_slept_under_net'], row['q_toilet_type']), ('yes', ''))

    def test_data_guide_describes_every_exported_column(self):
        self.fill('HH-065')
        self.confirm()
        columns = list(self.export()[0])
        guide = self.export('export-guide')
        self.assertEqual([row['column'] for row in guide], columns)
        self.assertTrue(all(row['meaning'] for row in guide))

    def test_a_draft_can_be_deleted_from_either_step_and_stays_deleted(self):
        self.start('Visited HH-041.')
        self.assertEqual(self.page.locator('[data-action="delete-visit"]').count(), 0)   # nothing saved yet
        self.page.locator('[data-action="fill-myself"]').click()
        self.page.locator('[data-action="delete-visit"]').wait_for()
        self.finish_later()
        self.sync()
        self.assertEqual(len(self.page.evaluate("api('/api/visits')")['visits']), 1)
        self.page.locator('.row', has_text='Visited HH-041.').click()
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        self.page.locator('[data-action="delete-visit"]').click()
        self.assertIn('Visited HH-041.', [r['note'] for r in self.records()])
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.page.locator('[data-action="delete-visit"]').click()
        self.page.locator('.start').wait_for()
        self.assertIn('synced', self.sync().lower())
        self.assertNotIn('Visited HH-041.', [r['note'] for r in self.records()])
        self.assertEqual(self.page.evaluate("api('/api/visits')")['visits'], [])

    def test_deleted_visit_is_removed_online_too(self):
        self.fill('HH-001')
        self.confirm()
        self.sync()
        self.page.evaluate("setRoute('records')")
        self.page.locator('.row', has_text='HH-001').click()
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.page.locator('[data-action="delete-visit"]').click()
        self.page.locator('.row', has_text='HH-001').wait_for(state='detached')
        self.sync()
        self.assertEqual(self.page.evaluate("api('/api/visits')")['visits'], [])

    NOTE = 'Visited HH-030. The mother and her two children were in. The family is doing well. Come back next week.'
    REPLY = {'household_code': {'value': 'HH-030', 'evidence': 'HH-030'}, 'households_visited': {'value': 1, 'evidence': 'Visited HH-030'},
             'people_present': {'value': 3, 'evidence': 'The mother and her two children were in'},
             'water_source': {'value': 'well', 'evidence': 'The family is doing well'},
             'follow_up_required': {'value': True, 'evidence': 'Come back next week'}, 'follow_up_type': {'value': None, 'evidence': None}}

    def read_note(self, reply=None):
        """Press "Find the details" with a stand-in for the model's reply."""
        with patch.dict(os.environ, {'AI_PROVIDER': 'ollama'}), patch('server.post_json', return_value={'message': {'content': json.dumps(reply or self.REPLY)}}):
            self.page.evaluate('refreshHealth()')
            self.page.locator('[data-action="read-note"]').click()
            self.page.locator('#visit-form').wait_for()

    def answers(self):
        return self.page.evaluate("Object.fromEntries(new FormData(document.querySelector('#visit-form')))")

    def test_only_supported_details_are_filled_and_the_rest_wait_for_the_worker(self):
        self.start(self.NOTE)
        self.read_note()
        answers = self.answers()
        self.assertEqual((answers['household_code'], answers['people_present'], answers.get('water_source'), answers['follow_up_required']), ('HH-030', '', None, 'true'))
        self.assertIn('Come back next week', self.page.locator('.source.found').all_inner_texts()[-1])
        self.assertIn('Come back next week', self.page.locator('mark').all_inner_texts())
        self.page.locator('[data-action="accept"][data-key="people_present"]').click()
        self.assertEqual(self.answers()['people_present'], '3')

    def test_worker_can_move_on_while_a_slow_ai_is_still_reading(self):
        self.start(self.NOTE)
        release = threading.Event()
        def slow(*args, **kwargs):
            release.wait(5)
            return {'message': {'content': json.dumps(self.REPLY)}}
        with patch.dict(os.environ, {'AI_PROVIDER': 'ollama'}), patch('server.post_json', side_effect=slow):
            self.page.evaluate('refreshHealth()')
            self.page.locator('[data-action="read-note"]').click()
            self.page.locator('[data-action="fill-myself"]').click()
            self.page.locator('[name=household_code]').fill('HH-031')
            release.set()
            self.page.wait_for_timeout(500)
        self.assertEqual(self.answers()['household_code'], 'HH-031')
        self.assertIsNone(self.answers().get('follow_up_required'))

    def test_the_worker_is_told_when_the_ai_did_not_read_the_note(self):
        self.start('Visited HH-033. Five people were present.')
        with patch.dict(os.environ, {'AI_PROVIDER': 'ollama'}), patch('server.post_json', side_effect=TimeoutError()):
            self.page.evaluate('refreshHealth()')
            self.page.locator('[data-action="read-note"]').click()
            self.page.locator('#visit-form').wait_for()
        self.assertIn('didn’t read this note', self.page.locator('.message.warn').inner_text())
        self.assertEqual(self.answers()['people_present'], '5')
        with patch.dict(os.environ, {'AI_PROVIDER': 'ollama'}), patch('server.post_json', return_value={'message': {'content': json.dumps({'people_present': {'value': 5, 'evidence': 'Five people were present'}})}}):
            self.page.locator('[data-action="retry-ai"]').click()
            self.page.locator('.message.warn').wait_for(state='detached')
            self.page.locator('#visit-form').wait_for()
        self.assertEqual(self.page.locator('.message.warn').count(), 0)

    def test_reading_again_clears_old_ai_answers_but_keeps_the_workers_own(self):
        self.start(self.NOTE)
        self.read_note()
        self.page.locator('[name=people_present]').fill('4')
        self.page.locator('[data-action="edit-note"]').click()
        self.page.locator('#note').fill('Visited HH-030.')
        self.read_note()
        answers = self.answers()
        self.assertEqual((answers['household_code'], answers['people_present'], answers.get('follow_up_required')), ('HH-030', '4', None))

    def test_answers_quoted_from_deleted_words_are_removed(self):
        self.start(self.NOTE)
        self.read_note()
        self.page.locator('[data-action="edit-note"]').click()
        self.page.locator('#note').fill('Visited HH-030.')
        self.page.locator('[data-action="fill-myself"]').click()
        self.page.locator('#visit-form').wait_for()
        answers = self.answers()
        self.assertEqual((answers['household_code'], answers.get('follow_up_required')), ('HH-030', None))

    def test_a_new_visit_never_overwrites_a_saved_one(self):
        self.fill('HH-001')
        self.confirm()
        self.start(self.NOTE)
        self.read_note()
        self.finish_later()
        codes = {r['household_code'] for r in self.records() if not r.get('example')}
        self.assertEqual(codes, {'HH-001', 'HH-030'})

    def test_no_screen_is_wider_than_a_small_phone(self):
        self.page.set_viewport_size({'width': 320, 'height': 640})
        self.start(self.NOTE)
        self.read_note()
        for step in ('note', 'check', 'confirm'):
            self.page.evaluate(f"goToStep('{step}')")
            self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), 320, step)
        for route in ('dashboard', 'records', 'reports', 'settings'):
            self.page.evaluate(f"setRoute('{route}')")
            self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), 320, route)


if __name__ == '__main__':
    unittest.main()
