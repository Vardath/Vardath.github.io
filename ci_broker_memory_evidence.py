"""Exact hosted evidence for two logical scopes on one memory process."""

DUTIES = {'active', 'long_term'}
SCOPES = ['active', 'long_term', 'useful']


def positive(value):
    return type(value) is int and value > 0


def instances(report):
    if not isinstance(report, dict) or report.get('ready') is not True:
        raise ValueError('Full broker was not ready')
    pid, memory = report.get('pid'), report.get('memory_model')
    if not positive(pid) or not isinstance(memory, dict):
        raise ValueError('Missing broker or memory identity')
    rows = memory.get('instances')
    if (type(memory.get('configured_instances')) is not int or memory['configured_instances'] != 1
            or type(memory.get('resident_instances')) is not int or memory['resident_instances'] != 1
            or memory.get('recall_scopes') != SCOPES or not isinstance(rows, list)
            or len(rows) != 1 or not isinstance(rows[0], dict)):
        raise ValueError('Exactly one memory worker and three logical scopes are required')
    row = rows[0]
    worker = row.get('pid')
    models = report.get('models') or {}
    if (row.get('instance') != 1 or row.get('duty') != 'shared' or row.get('resident') is not True
            or not positive(worker) or memory.get('pid') != worker
            or worker in {pid, (report.get('receptionist_model') or {}).get('pid'),
                          *(item.get('pid') for item in models.values())}):
        raise ValueError('Unexpected native shared memory identity')
    for key in ('attempted', 'completed', 'failed', 'empty_answers', 'restart_attempts'):
        if type(row.get(key)) is not int or row[key] < 0:
            raise ValueError('Missing or invalid memory worker counters')
    return pid, row


def snapshots(before, after, duty, *, generations=2, recovered_empty_final=False):
    if duty not in DUTIES or type(generations) is not int or generations < 1:
        raise ValueError('Invalid expected memory dispatch')
    start_pid, first = instances(before)
    finish_pid, last = instances(after)
    if (start_pid != finish_pid or first['pid'] != last['pid']
            or first['restart_attempts'] != last['restart_attempts']):
        raise ValueError('Broker or memory worker restarted during scoped recall')
    recovered = int(recovered_empty_final)
    expected = {'attempted': generations + recovered, 'completed': generations,
                'failed': recovered, 'empty_answers': recovered}
    if any(last[k] - first[k] != n for k, n in expected.items()):
        raise ValueError('Scoped recall did not use precisely the verified shared-worker generations')
    return {'broker_pid': finish_pid, 'duty': duty, 'completed_generations': generations,
            'memory_worker_pid': last['pid']}
