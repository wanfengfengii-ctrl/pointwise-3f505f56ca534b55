from shift.runtime import initialize
from tests.support import Lab


class ShiftTests(Lab):
    def test_pending_close(self):
        self.open_shift('A')
        self.issue('a', self.seed_proof('A'))
        self.submit(self.prepare('a'))
        held = self.prepare('a')
        result = self.close_shift()
        self.assertEqual(result, {'status': 'pending', 'shift_id': 'morning',
                                  'pending': [{'sign_id': 'A', 'reason': 'pending_issue'}]})
        self.expect_error('unknown_report', 404, self.get, '/report', report_id=1)
        self.submit(held)
        closed = self.close_shift()
        self.assertEqual(closed['report_id'], 1)
        self.assertEqual(self.get('/report', report_id=1)['items'][0]['completion']['sequence'], 2)

    def test_all_signs(self):
        self.open_shift('A', 'B')
        self.publish('a', self.seed_proof('A'))
        self.assertEqual(self.close_shift()['pending'], [{'sign_id': 'B', 'reason': 'unissued'}])
        self.expect_error('unknown_report', 404, self.get, '/report', report_id=1)
        self.issue('b', self.seed_proof('B'))
        self.submit(self.prepare('b'))
        self.assertEqual(self.close_shift()['pending'], [{'sign_id': 'B', 'reason': 'pending_issue'}])
        self.expect_error('unknown_report', 404, self.get, '/report', report_id=1)
        self.assertEqual(self.finish('b')['status'], 'completed')
        result = self.close_shift()
        self.assertEqual(result['status'], 'closed')
        report = self.get('/report', report_id=result['report_id'])
        self.assertEqual([item['sign_id'] for item in report['items']], ['A', 'B'])

    def test_frozen_report(self):
        self.open_shift('A')
        initial = self.seed_proof('A')
        first = self.publish('first', initial)
        before = self.screen()
        settled = self.close_shift()
        original = self.get('/report', report_id=settled['report_id'])
        item, = original['items']
        self.assertEqual(item['frame'], before)
        self.assertEqual(item['revision'], initial)
        self.assertEqual(item['request_writes'], first['writes'])
        self.assertEqual([origin['write'] for origin in item['slot_origins']], first['writes'])
        newer = self.proof('A', ['南门', '三层'], 'later-source')
        self.publish('next', newer)
        self.services.close()
        initialize(self.root)
        self.reopen()
        self.assertEqual(self.text(), ['南门', '三层'])
        self.assertEqual(self.lookup('first'), first)
        self.assertEqual(self.get('/revision', revision_id=initial['revision_id']), initial)
        fetched = self.get('/report', report_id=settled['report_id'])
        self.scenario('n8', {'old': ['东门', '二层'], 'current': ['南门', '三层']},
                      ['南门', '三层'], self.text(), original, fetched,
                      ['shift/close.py', 'shift/checklist.py', 'shift/reports.py'],
                      '用签发时独立读取的画面、冻结稿和实显原账对照重开后的报告')
        self.assertEqual(self.close_shift(), settled)

    def test_slot_retains_original_source(self):
        self.open_shift('A')
        first = self.publish('first', self.seed_proof('A'))
        second = self.proof('A', ['东门', '三层'], 'correction')
        second_receipt = self.publish('second', second)
        result = self.close_shift()
        item, = self.get('/report', report_id=result['report_id'])['items']
        self.assertEqual(item['revision']['source']['source_id'], 'correction')
        self.assertEqual([slot['source']['source_id'] for slot in item['slot_origins']],
                         ['guide-A', 'correction'])
        self.assertEqual([slot['write']['visible_id'] for slot in item['slot_origins']],
                         [first['writes'][0]['visible_id'], second_receipt['writes'][0]['visible_id']])

    def test_unknown_report(self):
        self.expect_error('unknown_report', 404, self.get, '/report', report_id=73)
