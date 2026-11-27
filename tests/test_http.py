from tests.support import Lab


class HttpContractTests(Lab):
    def test_invalid_inputs_have_no_effect(self):
        before = self.screen()
        proof = self.seed_proof('A')
        self.expect_error('invalid_integer', 400, self.post, '/issue', request_id='bad',
                          sign_id='A', revision_id=True)
        self.expect_error('invalid_fields', 400, self.post, '/freeze', sign_id='A')
        self.expect_error('expected_text_array', 400, self.post, '/preview', sign_id='A',
                          profile_id='compact', body=[1])
        self.expect_error('invalid_integer', 400, self.get, '/revision', revision_id='wrong')
        self.expect_error('unknown_request', 404, self.lookup, 'bad')
        self.assertEqual(self.get('/revision', revision_id=proof['revision_id']), proof)
        self.assertEqual(self.screen(), before)

    def test_exact_step_replay_and_conflict(self):
        self.issue('step', self.seed_proof('A'))
        command = self.prepare('step')
        self.expect_error('invalid_slot_text', 409, self.submit, {**command, 'text': '错字'})
        self.assertEqual(self.screen()['sequence'], 0)
        original = self.submit(command)
        self.expect_error('step_conflict', 409, self.submit, {**command, 'text': '错字'})
        self.expect_error('step_conflict', 409, self.submit, {**command, 'sign_id': 'B'})
        self.assertEqual(self.submit(command), original)
        self.assertEqual(self.screen()['sequence'], 1)
        self.assertEqual(self.screen('B')['sequence'], 0)
