import argparse
import json
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from dispatch.delivery import DisplayClient
from dispatch.receipts import create_receipts
from dispatch.reconcile import issue, lookup, prepare_step
from dispatch.requests import create_requests
from display.acceptance import create_acceptances
from display.frame import create_frames, seed_frames
from display.history import create_history
from display.http import serve_display
from layout.catalog import Sign, create_catalog, seed_signs
from layout.copy import create_drafts, read_draft, save_draft, seed_drafts, supplied_draft
from layout.preview import preview
from layout.profiles import ScreenProfile, create_profiles, seed_profiles
from proof.approval import freeze
from proof.retrieval import get_revision
from proof.revisions import create_revisions
from protocol import (BusinessError, JsonHandler, connect, fields, integer, label, query_number,
                      request_json, running, strings, transaction)
from shift.close import close_shift
from shift.opening import create_shifts, open_shift
from shift.reports import create_reports, report


SAMPLE = Path(__file__).resolve().parents[1] / 'sample' / 'exhibition.json'


def initialize(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    sample = json.loads(SAMPLE.read_text(encoding='utf-8'))
    signs = tuple(Sign(**sign) for sign in sample['signs'])
    profiles = tuple(ScreenProfile(**profile) for profile in sample['profiles'])
    drafts = tuple(supplied_draft(draft) for draft in sample['drafts'])
    house_path, display_path = root / 'hall.sqlite3', root / 'display.sqlite3'
    with closing(connect(house_path)) as house, transaction(house, write=True):
        for create in (create_catalog, create_profiles, create_drafts, create_revisions,
                       create_requests, create_receipts, create_shifts, create_reports):
            create(house)
        seed_signs(house, signs)
        seed_profiles(house, profiles)
        seed_drafts(house, drafts)
    with closing(connect(display_path)) as panel, transaction(panel, write=True):
        create_catalog(panel)
        create_frames(panel)
        create_acceptances(panel)
        create_history(panel)
        seed_signs(panel, signs)
        seed_frames(panel)
    return house_path, display_path


class ConsoleHandler(JsonHandler):
    def route(self, method, path, data):
        client = self.server.display_client
        with closing(connect(self.server.db_path)) as db:
            if (method, path) == ('POST', '/issue'):
                request, sign, revision = fields(data, 'request_id', 'sign_id', 'revision_id')
                return issue(db, client, label(request), label(sign), integer(revision))
            if (method, path) == ('POST', '/close'):
                shift_id, = fields(data, 'shift_id')
                return close_shift(db, client, label(shift_id))
            writes = (method, path) in {
                ('POST', '/draft'), ('POST', '/freeze'), ('POST', '/open'),
                ('GET', '/lookup'), ('POST', '/prepare-step'),
            }
            with transaction(db, write=writes):
                return self._route(db, client, method, path, data)

    def _route(self, db, client, method, path, data):
        match method, path:
            case 'GET', '/draft':
                sign, = fields(data, 'sign_id')
                return read_draft(db, label(sign))
            case 'POST', '/draft':
                return save_draft(db, supplied_draft(data))
            case 'POST', '/preview':
                if isinstance(data, dict) and set(data) == {'sign_id'}:
                    draft = read_draft(db, label(data['sign_id']))
                    return preview(db, draft.sign_id, draft.profile_id, draft.body)
                sign, profile, body = fields(data, 'sign_id', 'profile_id', 'body')
                return preview(db, label(sign), label(profile), strings(body))
            case 'POST', '/freeze':
                return freeze(db, supplied_draft(data))
            case 'GET', '/revision':
                number, = fields(data, 'revision_id')
                return get_revision(db, query_number(number))
            case 'POST', '/open':
                shift_id, signs = fields(data, 'shift_id', 'sign_ids')
                return open_shift(db, label(shift_id), [label(sign) for sign in strings(signs)])
            case 'POST', '/prepare-step':
                request, = fields(data, 'request_id')
                return prepare_step(db, client, label(request))
            case 'GET', '/lookup':
                request, = fields(data, 'request_id')
                return lookup(db, client, label(request))
            case 'GET', '/report':
                number, = fields(data, 'report_id')
                return report(db, query_number(number))
            case _:
                raise BusinessError('unknown_route', 404)


def serve_console(db_path, display_url, port=0):
    server = ThreadingHTTPServer(('127.0.0.1', port), ConsoleHandler)
    server.db_path = db_path
    server.display_client = DisplayClient(display_url)
    return server


def run_demo():
    with TemporaryDirectory(prefix='qingli-exhibit-') as directory:
        house, panel = initialize(directory)
        with running(serve_display(panel)) as panel_url, running(serve_console(house, panel_url)) as console:
            client = DisplayClient(panel_url)

            def post(path, **body):
                return request_json(console, 'POST', path, data=body)

            def get(path, **query):
                return request_json(console, 'GET', path, query=query)

            def finish(sign, request, revision):
                result = post('/issue', sign_id=sign, request_id=request, revision_id=revision)
                while result['status'] == 'pending':
                    delivery = post('/prepare-step', request_id=request)['delivery']
                    if delivery is None:
                        break
                    client.submit_step(delivery)
                    result = get('/lookup', request_id=request)
                if result['status'] != 'completed':
                    raise RuntimeError(f'exhibit did not complete: {result}')
                return result

            post('/open', shift_id='morning', sign_ids=['A', 'B'])
            overflow = post('/preview', sign_id='A', profile_id='compact', body=['甲乙丙丁戊'])
            if overflow['diagnostics'] != ['overflow'] or len(overflow['lines']) != 3:
                raise RuntimeError('incorrect preview capacity result')
            print('预览诊断', json.dumps(overflow, ensure_ascii=False))
            for sign in ('A', 'B'):
                draft = get('/draft', sign_id=sign)
                revision = post('/freeze', **draft)
                finish(sign, 'first-' + sign, revision['revision_id'])
            correction = post('/draft', **{**get('/draft', sign_id='A'), 'body': ['西门', '一层']})
            revision = post('/freeze', **correction)
            post('/issue', request_id='correction', sign_id='A', revision_id=revision['revision_id'])
            first = post('/prepare-step', request_id='correction')['delivery']
            client.submit_step(first)
            partial = client.read_screen('hall', 'A')
            if [line['text'] for line in partial['slots']] != ['西门', '二层']:
                raise RuntimeError('incorrect partial display')
            print('局刷中', json.dumps(partial, ensure_ascii=False))
            before_close = post('/close', shift_id='morning')
            if before_close['status'] != 'pending':
                raise RuntimeError('shift closed before display completion')
            replacement = post('/freeze', **{**correction, 'body': ['南门', '三层'], 'source_id': 'notice-2'})
            finish('A', 'replacement', replacement['revision_id'])
            closed = post('/close', shift_id='morning')
            saved = get('/report', report_id=closed['report_id'])
            pages = [[line['text'] for line in item['frame']['slots']] for item in saved['items']]
            if pages != [['南门', '三层'], ['北门', '大厅']]:
                raise RuntimeError(f'incorrect handover frames: {pages}')
            if saved['items'][0]['revision']['source']['source_id'] != 'notice-2':
                raise RuntimeError('incorrect handover source')
            print('结班报告', json.dumps(saved, ensure_ascii=False))
            return saved


def main():
    parser = argparse.ArgumentParser(description='青栎巡展展签服务')
    parser.add_argument('--data', default='.state')
    actions = parser.add_subparsers(dest='action', required=True)
    actions.add_parser('init')
    actions.add_parser('demo')
    display = actions.add_parser('display')
    display.add_argument('--port', type=int, default=8021)
    console = actions.add_parser('console')
    console.add_argument('--port', type=int, default=8020)
    console.add_argument('--display-url', default='http://127.0.0.1:8021')
    scope = parser.parse_args()
    if scope.action == 'demo':
        run_demo()
        return
    house, panel = initialize(scope.data)
    if scope.action == 'init':
        print(json.dumps({'console': str(house), 'display': str(panel)}))
        return
    server = (serve_display(panel, scope.port) if scope.action == 'display'
              else serve_console(house, scope.display_url, scope.port))
    with server:
        print(f'{scope.action}: http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()
