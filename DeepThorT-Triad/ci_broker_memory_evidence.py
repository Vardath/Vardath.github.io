"""Check real broker health snapshots around one synthetic scoped recall.

A direct-engine fixture never produces this evidence; the caller must fetch
the snapshots over the installed, authenticated local broker. It must run in
a disposable installation with no other callers.
"""

DUTIES = {'active', 'long_term'}


def snapshots(before, after, duty, *, generations=2, recovered_empty_final=False):
    """Verify the requested memory worker handled every native generation."""
    if duty not in DUTIES or type(generations) is not int or generations < 1:
        raise ValueError('Invalid expected memory dispatch')
    start_pid, start = instances(before)
    finish_pid, finish = instances(after)
    if start_pid != finish_pid:
        raise ValueError('Broker restarted during scoped recall')
    for lane in DUTIES:
        first, last = start[lane], finish[lane]
        if first['pid'] != last['pid'] or first['restart_attempts'] != last['restart_attempts']:
            raise ValueError('Memory worker restarted during scoped recall')
        expected = generations if lane == duty else 0
        recovered = int(lane == duty and recovered_empty_final)
        if last['empty_answers'] - first['empty_answers'] != recovered:
            raise ValueError('Retry did not recover a classified empty final reply')
        counters = {'attempted': expected + recovered, 'completed': expected, 'failed': recovered}
        for key, count in counters.items():
            if last[key] - first[key] != count:
                raise ValueError('Scoped recall used the wrong worker, failed, or retried')
    return {'broker_pid': finish_pid, 'duty': duty, 'completed_generations': generations,
            'memory_worker_pid': finish[duty]['pid']}


def _positive_integer(value):
    return type(value) is int and value > 0


def instances(report):
    if not isinstance(report, dict) or report.get('ready') is not True:
        raise ValueError('Full broker was not ready')
    pid = report.get('pid')
    memory = report.get('memory_model')
    if not _positive_integer(pid) or not isinstance(memory, dict):
        raise ValueError('Missing broker or memory identity')
    rows = memory.get('instances')
    if (memory.get('configured_instances') != 2 or memory.get('resident_instances') != 2
            or not isinstance(rows, list) or len(rows) != 2):
        raise ValueError('Both configured memory workers must be resident')
    by_duty = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Invalid memory worker identity')
        duty, worker = row.get('duty'), row.get('pid')
        if (not isinstance(duty, str) or duty not in DUTIES or duty in by_duty
                or row.get('resident') is not True or not _positive_integer(worker) or worker == pid):
            raise ValueError('Unexpected or duplicate memory worker identity')
        for key in ('attempted', 'completed', 'failed', 'empty_answers', 'restart_attempts'):
            if type(row.get(key)) is not int or row[key] < 0:
                raise ValueError('Missing or invalid memory worker counters')
        by_duty[duty] = row
    if len({row['pid'] for row in by_duty.values()}) != 2:
        raise ValueError('Both duties reported the same native process')
    return pid, by_duty
