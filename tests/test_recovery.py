from concurrent.futures import ThreadPoolExecutor

from tests.support import Lab


class RecoveryTests(Lab):
    def test_request_conflict(self):
        original = self.seed_proof('A')
        completed = self.publish('fixed', original)
        changed = self.proof('A', ['西门', '一层'])
        neighbor = self.seed_proof('B')
        before = self.screen()
        self.reopen()
        self.assertEqual(self.issue('fixed', original), completed)
        self.expect_error('request_conflict', 409, self.issue, 'fixed', changed)
        self.expect_error('request_conflict', 409, self.issue, 'fixed', neighbor)
        self.assertEqual(self.lookup('fixed'), completed)
        self.assertEqual(self.screen(), before)

    def test_accept_reply_loss(self):
        self.publish('base', self.seed_proof('A'))
        self.publish('neighbor', self.seed_proof('B'))
        before_neighbor = self.screen('B')
        first_target = self.proof('A', ['西门', '一层'])
        self.issue('R1', first_target)
        first = self.prepare('R1')
        original = self.submit(first)
        held = self.prepare('R1')
        next_target = self.proof('A', ['东门', '三层'])
        self.drop('/accept')
        self.assertEqual(self.issue('R2', next_target)['status'], 'pending')
        self.assertEqual(self.screen()['active_request_id'], 'R2')
        self.assertEqual(self.text(), ['西门', '二层'])
        self.expect_error('stale_step', 409, self.submit, held)
        self.reopen()
        self.expect_error('request_conflict', 409, self.issue, 'R2', first_target)
        self.assertEqual(self.issue('R2', next_target)['status'], 'pending')
        self.assertEqual(self.finish('R2')['status'], 'completed')
        self.assertEqual(self.text(), ['东门', '三层'])
        after = self.screen()
        self.assertEqual(self.issue('R2', next_target), self.lookup('R2'))
        self.assertEqual(self.submit(first), original)
        self.assertEqual(self.screen(), after)
        self.assertEqual(self.lookup('R1')['writes'], [original])
        self.assertEqual(self.lookup('R1')['status'], 'superseded')
        self.assertEqual(self.screen('B'), before_neighbor)

    def test_delayed_acceptance_keeps_newer_target(self):
        old = self.proof('A', ['西门', '二层'])
        newer = self.proof('A', ['南门', '三层'])
        self.drop('/accept', 'before')
        self.assertEqual(self.issue('older', old)['status'], 'pending')
        self.assertIsNone(self.evidence('older')['acceptance'])
        completed = self.publish('newer', newer)
        self.reopen()
        delayed = self.issue('older', old)
        self.assertEqual(delayed['status'], 'superseded')
        self.assertEqual(delayed['superseded_by'], 'newer')
        self.assertEqual(delayed['writes'], [])
        self.assertEqual(self.lookup('newer'), completed)
        self.assertEqual(self.text(), ['南门', '三层'])

    def test_simultaneous_duplicate_step(self):
        self.issue('parallel', self.seed_proof('A'))
        delivery = self.prepare('parallel')
        with ThreadPoolExecutor(max_workers=2) as workers:
            pending = [workers.submit(self.submit, delivery) for _ in range(2)]
            first, second = [call.result() for call in pending]
        self.assertEqual(first, second)
        self.assertEqual(self.screen()['sequence'], 1)
        self.assertEqual(self.lookup('parallel')['writes'], [first])
