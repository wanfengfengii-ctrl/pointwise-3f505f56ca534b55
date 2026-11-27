from protocol import transaction
from shift.checklist import collect_checklist
from shift.opening import get_shift, mark_closed
from shift.reports import store_report


def close_shift(db, client, shift_id):
    with transaction(db, write=True):
        shift = get_shift(db, shift_id)
        if shift.report_id is not None:
            return {'status': 'closed', 'shift_id': shift_id, 'report_id': shift.report_id}
        checklist = collect_checklist(db, client, shift)
        pending = [{'sign_id': item.sign_id, 'reason': item.reason}
                   for item in checklist if item.reason is not None]
        if pending:
            return {'status': 'pending', 'shift_id': shift_id, 'pending': pending}
        saved = store_report(db, shift_id, [item.snapshot for item in checklist])
        mark_closed(db, shift_id, saved.report_id)
        return {'status': 'closed', 'shift_id': shift_id, 'report_id': saved.report_id}
