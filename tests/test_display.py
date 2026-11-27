from protocol import BusinessError, TransportError
from tests.support import Lab


class DisplayTests(Lab):
    def test_open_unknown(self):
        self.expect_error('unknown_sign', 404, self.open_shift, 'A', 'missing')
        self.expect_error('unknown_shift', 404, self.close_shift)
        self.assertEqual(self.open_shift('A')['sign_ids'], ['A'])

    def test_normal_issue(self):
        self.open_shift('A')
        proof = self.seed_proof('A')
        self.assertEqual(self.issue('display', proof)['status'], 'pending')
        first = self.submit(self.prepare('display'))
        held = self.prepare('display')
        self.assertEqual(held['slot'], 1)
        partial = self.text()
        incomplete = self.lookup('display')
        self.assertEqual(incomplete['status'], 'pending')
        self.assertEqual(incomplete['writes'], [first])
        self.assertIsNone(incomplete['completion'])
        final = self.submit(held)
        receipt = self.lookup('display')
        self.assertEqual(receipt['writes'], [first, final])
        self.assertEqual(receipt['completion']['sequence'], final['sequence'])
        self.scenario('n3', ['东门', '二层'], ['东门'], partial,
                      {'status': 'completed', 'text': ['东门', '二层']},
                      {'status': receipt['status'], 'text': self.text()},
                      ['dispatch/reconcile.py', 'display/refresh.py', 'display/frame.py'],
                      '分别读首条实际提交后和末条实际提交后的固定样例')

    def test_shorter_revision(self):
        self.publish('long', self.seed_proof('A'))
        proof = self.proof('A', ['东门'])
        self.assertEqual(self.issue('short', proof)['status'], 'pending')
        clear = self.prepare('short')
        self.assertEqual((clear['slot'], clear['text']), (1, None))
        actual = self.submit(clear)
        self.assertEqual(self.text(), ['东门'])
        self.assertEqual(self.lookup('short')['writes'], [actual])
        self.assertEqual(self.lookup('short')['status'], 'completed')

    def test_same_frame(self):
        first = self.publish('first', self.seed_proof('A'))
        current = self.screen()
        second = self.issue('same', self.proof('A', ['东门', '二层'], 'new-origin'))
        self.assertEqual(second['status'], 'completed')
        self.assertEqual(second['writes'], [])
        self.assertEqual(second['completion']['sequence'], first['completion']['sequence'])
        self.assertEqual(self.screen()['slots'], current['slots'])
        self.assertEqual(self.screen()['sequence'], current['sequence'])
        self.assertEqual(self.lookup('first'), first)

    def test_unknown_sign(self):
        self.expect_error('unknown_sign', 404, self.screen, 'absent')
        self.expect_error('unknown_sign', 404, self.screen, 'A', 'other-screen')

    def test_unknown_request(self):
        self.expect_error('unknown_request', 404, self.lookup, 'absent')

    def test_revision_scope(self):
        wrong = self.seed_proof('A')
        before = self.screen('B')
        self.expect_error('revision_scope', 409, self.post, '/issue',
                          request_id='wrong', sign_id='B', revision_id=wrong['revision_id'])
        self.expect_error('unknown_request', 404, self.lookup, 'wrong')
        self.assertIsNone(self.evidence('wrong')['acceptance'])
        self.assertEqual(self.screen('B'), before)

    def test_lost_reply(self):
        proof = self.seed_proof('A')
        self.issue('lost', proof)
        command = self.prepare('lost')
        self.drop('/step')
        with self.assertRaises(TransportError):
            self.submit(command, through_relay=True)
        partial = self.screen()
        self.assertEqual(self.text(), ['东门'])
        original, = self.evidence('lost')['writes']
        self.reopen()
        self.assertEqual(self.issue('lost', proof)['status'], 'pending')
        replay = self.submit(command)
        self.assertEqual(self.screen(), partial)
        self.assertEqual(self.lookup('lost')['writes'], [original])
        self.scenario('n5', command, {'visible_id': 'A:1', 'sequence': 1},
                      {key: replay[key] for key in ('visible_id', 'sequence')},
                      original, replay, ['display/history.py', 'display/refresh.py', 'dispatch/reconcile.py'],
                      '空签第一笔实际序应为一，重开复领与屏端实际原账逐字段比较')
        self.assertEqual(self.finish('lost')['status'], 'completed')

    def replacement_scene(self):
        self.open_shift('A', 'B')
        self.publish('base-A', self.seed_proof('A'))
        self.publish('base-B', self.seed_proof('B'))
        original = self.proof('A', ['西门', '一层'], 'notice-1')
        self.issue('R1', original)
        first = self.prepare('R1')
        self.drop('/step')
        with self.assertRaises(TransportError):
            self.submit(first, through_relay=True)
        self.assertEqual(self.text(), ['西门', '二层'])
        old_write, = self.evidence('R1')['writes']
        held = self.prepare('R1')
        self.assertEqual(held['slot'], 1)
        return first, held, old_write

    def test_late_delivery(self):
        first, held, old_write = self.replacement_scene()
        neighbor = self.screen('B')
        self.publish('R2', self.proof('A', ['南门', '三层'], 'notice-2'))
        before = self.screen()
        rejection = None
        try:
            self.submit(held)
        except BusinessError as error:
            rejection = (error.code, error.status)
        actual = self.text()
        self.assertEqual(actual, ['南门', '三层'], 'LATE_STEP_OVERWRITE')
        self.assertEqual(rejection, ('stale_step', 409))
        self.assertEqual(self.submit(first), old_write)
        self.assertEqual(self.screen(), before)
        self.assertEqual(self.lookup('R1')['status'], 'superseded')
        self.assertEqual(self.lookup('R1')['writes'], [old_write])
        self.assertEqual(self.screen('B'), neighbor)
        self.publish('neighbor-next', self.proof('B', ['北门', '前厅']))
        self.assertEqual(self.text('B'), ['北门', '前厅'])
        self.scenario('n6', {'held': held, 'new': ['南门', '三层']},
                      ['南门', '三层'], actual, [0], [entry['slot'] for entry in self.lookup('R1')['writes']],
                      ['dispatch/reconcile.py', 'display/acceptance.py', 'display/refresh.py'],
                      '读 R2 完成之后的实际画面与 R1 唯一应存的上条实显')

    def test_reused_text(self):
        _, _, old_write = self.replacement_scene()
        self.issue('R2', self.proof('A', ['东门', '三层']))
        result = self.finish('R2')
        self.assertEqual(self.text(), ['东门', '三层'], 'REUSED_TEXT_NOT_RESTORED')
        self.assertEqual(result['status'], 'completed')
        self.assertEqual([write['slot'] for write in result['writes']], [0, 1])
        self.assertEqual(self.lookup('R1')['writes'], [old_write])
