from shift.runtime import initialize
from tests.support import Lab


class ProofTests(Lab):
    def test_exact_fit(self):
        body = ['东门', '二层']
        viewed = self.preview(body)
        saved = self.seed_proof('A')
        read = self.get('/revision', revision_id=saved['revision_id'])
        self.assertEqual(saved, read)
        self.assertEqual(viewed['diagnostics'], [])
        self.assertEqual(viewed['max_lines'], 2)
        self.assertEqual([line['text'] for line in read['lines']], body)
        self.scenario('n1', {'body': body, 'width': 2, 'max_lines': 2}, [2, 2],
                      [line['cells'] for line in viewed['lines']],
                      {'source_id': 'guide-A', 'source_note': '巡展厅入口导览原单'}, read['source'],
                      ['layout/wrap.py', 'layout/preview.py', 'proof/revisions.py'],
                      '手数每条两个码位并核对样例原单')

    def test_wrap_order(self):
        body = ['甲 乙\r\n丁', ' \n', '东门']
        viewed = self.preview(body, 'study')
        saved = self.proof('A', body, profile='study')
        read = self.get('/revision', revision_id=saved['revision_id'])
        expected = [('甲 ', 0, 0, 2), ('乙', 0, 2, 3), ('丁', 0, 5, 6), ('东门', 2, 0, 2)]
        self.scenario('n1.wrap_order', body, expected,
                      [(line['text'], line['entry'], line['start'], line['end']) for line in viewed['lines']],
                      expected, [(line['origin']['original'], line['origin']['entry'],
                                  line['origin']['start'], line['origin']['end']) for line in read['lines']],
                      ['layout/wrap.py', 'proof/provenance.py', 'proof/revisions.py'],
                      '手数条目内码位，CRLF 占源条目两个码位')

    def test_repeated_text(self):
        saved = self.proof('A', ['东门', '东门'], 'repeat-source')
        read = self.get('/revision', revision_id=saved['revision_id'])
        self.assertEqual(read['source']['source_id'], 'repeat-source')
        self.assertEqual([(line['slot'], line['text'], line['origin']) for line in read['lines']], [
            (0, '东门', {'entry': 0, 'start': 0, 'end': 2, 'original': '东门'}),
            (1, '东门', {'entry': 1, 'start': 0, 'end': 2, 'original': '东门'}),
        ])
        self.publish('identical-text', saved)
        self.assertEqual(self.text(), ['东门', '东门'])

    def test_edit_after_freeze(self):
        original = self.seed_proof('A')
        draft = self.get('/draft', sign_id='A')
        self.post('/draft', **{**draft, 'body': ['南门'], 'source_id': 'corrected'})
        self.assertEqual([line['text'] for line in self.post('/preview', sign_id='A')['lines']], ['南门'])
        self.assertEqual(self.get('/revision', revision_id=original['revision_id']), original)

    def test_init_preserves_edits(self):
        draft = self.get('/draft', sign_id='A')
        edited = self.post('/draft', **{**draft, 'body': ['南门', '一层'], 'source_id': 'correction'})
        self.services.close()
        initialize(self.root)
        initialize(self.root)
        self.reopen()
        self.assertEqual(self.get('/draft', sign_id='A'), edited)
        self.assertEqual([line['text'] for line in self.post('/preview', sign_id='A')['lines']],
                         ['南门', '一层'])

    def test_overflow(self):
        before = self.seed_proof('A')['revision_id']
        body = ['甲乙丙丁戊']
        result = self.preview(body)
        error = self.expect_error('invalid_proof', 422, self.proof, 'A', body)
        self.assertEqual(error.details['diagnostics'], ['overflow'])
        self.expect_error('unknown_revision', 404, self.get, '/revision', revision_id=before + 1)
        after = self.seed_proof('A')['revision_id']
        self.scenario('n2', body, ['甲乙', '丙丁', '戊'], [line['text'] for line in result['lines']],
                      {'diagnostics': ['overflow'], 'allocated_ids': 1},
                      {'diagnostics': result['diagnostics'], 'allocated_ids': after - before},
                      ['layout/wrap.py', 'layout/preview.py', 'proof/approval.py', 'proof/revisions.py'],
                      '两格每条，五个码位需要三条，失败时下一个稿号未被占用')

    def test_empty_body(self):
        self.assertEqual(self.preview(['', ' \n', '\t'])['diagnostics'], ['empty_body'])
        error = self.expect_error('invalid_proof', 422, self.proof, 'A', [])
        self.assertEqual(error.details['diagnostics'], ['empty_body'])
        self.expect_error('unknown_revision', 404, self.get, '/revision', revision_id=1)

    def test_unknown_profile(self):
        self.assertEqual(self.preview(['有字'], 'unknown')['diagnostics'], ['unknown_profile'])
        error = self.expect_error('invalid_proof', 422, self.proof, 'A', ['有字'], profile='unknown')
        self.assertEqual(error.details['diagnostics'], ['unknown_profile'])
