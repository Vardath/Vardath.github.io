import copy
import unittest

from ci_broker_memory_evidence import snapshots


def health():
    return {'ready':True,'pid':990,'memory_model':{
        'configured_instances':1,'resident_instances':1,'pid':101,
        'recall_scopes':['active','long_term','useful'],
        'instances':[{'instance':1,'duty':'shared','pid':101,'resident':True,
          'attempted':0,'completed':0,'failed':0,'empty_answers':0,'restart_attempts':0}]}}


def finished(before, index):
    after = copy.deepcopy(before)
    row = after['memory_model']['instances'][index]
    row.update(attempted=2, completed=2)
    return after


class BrokerMemoryEvidenceTests(unittest.TestCase):
    def test_only_named_process_completes_two_real_dispatches(self):
        before = health()
        for index, duty in enumerate(('active', 'long_term')):
            with self.subTest(duty=duty):
                self.assertEqual(snapshots(before, finished(before, 0), duty), {
                    'broker_pid': 990, 'duty': duty, 'completed_generations': 2,
                    'memory_worker_pid': 101})

    def test_second_process_is_rejected(self):
        before=health()
        after=finished(before,0)
        after['memory_model']['instances'].append(dict(after['memory_model']['instances'][0],pid=102))
        with self.assertRaises(ValueError):
            snapshots(before,after,'active')

    def test_no_work_cannot_pass(self):
        with self.assertRaisesRegex(ValueError, 'shared-worker'):
            snapshots(health(), health(), 'active')

    def test_restarted_worker_cannot_pass(self):
        before = health()
        for key, value in (('pid', 111), ('restart_attempts', 1)):
            with self.subTest(key=key):
                after = finished(before, 0)
                after['memory_model']['instances'][0][key] = value
                if key=='pid':after['memory_model']['pid']=value
                with self.assertRaisesRegex(ValueError, 'restarted'):
                    snapshots(before, after, 'active')

    def test_retry_cannot_pass(self):
        before = health()
        after = finished(before, 0)
        after['memory_model']['instances'][0].update(attempted=3, failed=1)
        with self.assertRaisesRegex(ValueError, 'shared-worker'):
            snapshots(before, after, 'active')

    def test_missing_and_shared_identity_cannot_pass(self):
        before = health()
        for key, value in (('resident', False), ('pid', 102), ('attempted', True)):
            with self.subTest(key=key):
                after = finished(before, 0)
                after['memory_model']['instances'][0][key] = value
                with self.assertRaises(ValueError):
                    snapshots(before, after, 'active')


if __name__ == '__main__':
    unittest.main()
