import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.scheduled_tasks import ScheduledTasks

class RecurringTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'conversations.sqlite3'
        self.c=ConversationStore(self.path);self.s=ScheduledTasks(self.c)
    def create(self,occurrences=3,interval=900):
        return self.s.create('p','c','Check the report.',110,now=100,user_approved=True,
                             interval_seconds=interval,occurrences=occurrences)
    def release(self,now):
        return self.s.release_due('p',['c'],now=now,enabled=True)
    def respond(self,r,state='responded'):
        self.c.change(r['request_id'],state,'fixture result','report')
    def test_interval_count_and_durable_history(self):
        n=self.create(2)
        r=self.release(110);self.assertEqual(r['next_due_utc'],1010);self.assertEqual(r['remaining_runs'],1)
        self.respond(r)
        self.assertIsNone(self.release(1009))
        self.s=ScheduledTasks(ConversationStore(self.path))
        r2=self.release(1010);self.assertEqual(r2['remaining_runs'],0);self.assertIsNone(self.release(4000))
        self.assertEqual(self.s.rows('p','c')[0]['state'],'released')
        self.assertEqual(len(self.s.occurrences(n,'p','c')),2)
        self.assertEqual([x['prompt'] for x in self.c.thread('c')],['Check the report.']*2)
    def test_missed_intervals_and_no_overlap(self):
        self.create()
        r=self.release(3000)
        self.assertEqual(r['next_due_utc'],3710)
        self.assertIsNone(self.release(4000))
        self.respond(r)
        r2=self.release(4000)
        self.assertEqual(r2['next_due_utc'],4610)
        self.assertIsNone(self.release(4000))
        self.assertEqual(len(self.c.thread('c')),2)
    def test_failure_and_explicit_cancellation_stop_recurrence(self):
        n=self.create();r=self.release(110);self.respond(r,'failed')
        self.assertIsNone(self.release(1010));self.assertEqual(self.s.rows('p','c')[0]['pause_reason'],'previous_request_failed')
        other=self.create();self.assertTrue(self.s.cancel(other,'p','c',now=105))
        self.assertIsNone(self.release(3000))
        self.assertEqual(len(self.s.occurrences(n,'p','c')),1)
    def test_invalid_cadence_does_not_starve_other_due_work(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_calendar import parse_utc_due
        anchor=parse_utc_due('2026-01-31 08:00')
        feb=parse_utc_due('2026-02-28 08:00')
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'next_due_utc':feb}):
            bad=self.s.create('p','c','Calendar work',anchor,now=anchor-60,user_approved=True,
                              calendar_months=1,occurrences=None)
        first=self.release(anchor)
        self.assertEqual(first['schedule_id'],bad)
        self.respond(first)
        good=self.s.create('p','c','Independent work',feb+1,now=anchor,user_approved=True)
        with patch('deepthort_local.intelligence_calendar.expected',side_effect=ValueError('fixture recurrence failure')):
            released=self.release(feb+1)
        self.assertEqual(released['schedule_id'],good)
        saved=next(r for r in self.s.rows('p','c') if r['id']==bad)
        self.assertEqual((saved['pause_reason'],saved['due_utc'],saved['remaining_runs'],saved['released_count']),
                         ('recurrence_unavailable',feb,-1,1))
        self.assertEqual(len(self.s.occurrences(bad,'p','c')),1)
        self.s=ScheduledTasks(ConversationStore(self.path))
        self.assertIsNone(self.release(feb+2))
        with self.assertRaises(ValueError):
            self.s.resume(bad,'p','c',now=feb+2)
        self.assertTrue(self.s.resume(bad,'p','c',now=feb+2,acknowledge_failure=True))
        second=self.release(feb+2)
        self.assertEqual((second['schedule_id'],second['due_utc']),(bad,feb))
        self.assertEqual(len(self.s.occurrences(bad,'p','c')),2)
        self.assertEqual(self.c.get(first['request_id'])['state'],'responded')
        self.assertIsNone(self.release(feb+2))

    def test_concurrent_admission_and_validation(self):
        n=self.create()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:self.release(110),range(4)))
        self.assertEqual(sum(x is not None for x in results),1)
        self.assertEqual(len(self.s.occurrences(n,'p','c')),1)
        for occurrences,interval in ((1,900),(2**63,900),(2,59),(2,True),(2,None),(-1,900)):
            with self.assertRaises(ValueError):self.create(occurrences,interval)

    def test_calendar_recurrence_verified_before_creation_and_anchored_across_restart(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_calendar import parse_utc_due,expected
        anchor=parse_utc_due('2024-01-31 08:00')
        feb=parse_utc_due('2024-02-29 08:00')
        march=parse_utc_due('2024-03-31 08:00')
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'next_due_utc':feb}) as run:
            n=self.s.create('p','c','Calendar work',anchor,now=anchor-60,user_approved=True,
                            calendar_months=1,occurrences=3)
            run.assert_called_once_with('--calendar-recurrence',{'anchor':anchor,'after':anchor,'months':1})
        r=self.release(anchor)
        self.assertEqual(r['next_due_utc'],feb)
        self.respond(r)
        self.s=ScheduledTasks(ConversationStore(self.path))
        r2=self.release(feb)
        self.assertEqual(r2['next_due_utc'],march)
        self.respond(r2)
        r3=self.release(march)
        self.assertEqual(r3['remaining_runs'],0)
        self.assertEqual(len(self.s.occurrences(n,'p','c')),3)
        self.assertEqual(expected(anchor,parse_utc_due('2024-04-15 08:00'),1),
                         parse_utc_due('2024-04-30 08:00'))

    def test_invalid_calendar_and_library_disagreement_rejected(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_calendar import parse_utc_due
        anchor=parse_utc_due('2025-01-31 08:00')
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'next_due_utc':anchor}):
            with self.assertRaisesRegex(ValueError,'independent UTC'):
                self.s.create('p','c','Calendar work',anchor,now=anchor-60,user_approved=True,
                              calendar_months=1,occurrences=2)
        for bad in (True,0,13):
            with self.assertRaises(ValueError):
                self.s.create('p','c','Calendar work',anchor,now=anchor-60,user_approved=True,
                              calendar_months=bad,occurrences=2)
        with self.assertRaises(ValueError):
            self.s.create('p','c','Calendar work',anchor,now=anchor-60,user_approved=True,
                          calendar_months=1,interval_seconds=900,occurrences=2)
        self.assertEqual(self.s.rows('p','c'),[])
        with self.assertRaises(ValueError):parse_utc_due('2025-02-30 08:00')

    def test_cron_persists_and_coalesces_without_overlapping(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_calendar import parse_utc_due
        from deepthort_local.intelligence_cron import expected,canonical
        friday=parse_utc_due('2024-02-02 08:00')
        monday=parse_utc_due('2024-02-05 08:00')
        tuesday=parse_utc_due('2024-02-06 08:00')
        wednesday=parse_utc_due('2024-02-07 08:00')
        expression='0 8 * * 1-5'
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'next_due_utc':friday}) as run:
            n=self.s.create('p','c','Check reports',friday,now=friday-60,user_approved=True,
                            cron_expression=expression,occurrences=3)
            run.assert_called_once_with('--cron-recurrence',{'expression':canonical(expression),'after':friday-1})
        r=self.release(friday);self.assertEqual(r['next_due_utc'],monday)
        self.assertIsNone(self.release(tuesday))
        self.respond(r)
        self.s=ScheduledTasks(ConversationStore(self.path))
        r2=self.release(tuesday)
        self.assertEqual(r2['due_utc'],monday)
        self.assertEqual(r2['next_due_utc'],wednesday)
        self.assertEqual(len(self.s.occurrences(n,'p','c')),2)
        self.assertEqual(expected('0 0 29 2 *',parse_utc_due('2024-02-29 00:00')),
                         parse_utc_due('2028-02-29 00:00'))

    def test_cron_rejects_invalid_expression_and_mismatched_due(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_calendar import parse_utc_due
        from deepthort_local.intelligence_cron import canonical,expected
        due=parse_utc_due('2024-02-02 08:00')
        for invalid in ('0 25 * * *','0 8 * *','0 8 * * 8','*/0 * * * *','0 0 30 2 *'):
            with self.assertRaises(ValueError):expected(invalid,due)
        self.assertEqual(canonical('0 8 * * 7'),'0 8 * * 0')
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'next_due_utc':due+60}):
            with self.assertRaisesRegex(ValueError,'independent UTC'):
                self.s.create('p','c','Check reports',due,now=due-60,user_approved=True,
                              cron_expression='0 8 * * 1-5',occurrences=2)
        self.assertEqual(self.s.rows('p','c'),[])


    def test_indefinite_interval_survives_restart_coalesces_and_cancels(self):
        from deepthort_local.scheduled_tasks import INDEFINITE
        n=self.create(None,60)
        r=self.release(110)
        self.assertEqual(r['remaining_runs'],INDEFINITE)
        self.assertEqual(r['next_due_utc'],170)
        self.assertIsNone(self.release(10000))
        self.respond(r)
        self.s=ScheduledTasks(ConversationStore(self.path))
        r=self.release(10000)
        self.assertEqual(r['remaining_runs'],INDEFINITE)
        self.assertGreater(r['next_due_utc'],10000)
        self.respond(r)
        self.assertTrue(self.s.cancel(n,'p','c',now=10001))
        self.assertIsNone(self.release(20000))
        self.assertEqual(len(self.s.occurrences(n,'p','c')),2)

    def test_indefinite_calendar_and_cron(self):
        from unittest.mock import patch
        from deepthort_local.scheduled_tasks import INDEFINITE
        from deepthort_local.intelligence_calendar import parse_utc_due
        start=parse_utc_due('2024-01-31 08:00')
        feb=parse_utc_due('2024-02-29 08:00')
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'next_due_utc':feb}):
            self.s.create('p','c','Monthly',start,now=start-60,user_approved=True,
                          calendar_months=1,occurrences=None)
        r=self.release(start);self.assertEqual((r['next_due_utc'],r['remaining_runs']),(feb,INDEFINITE))
        self.respond(r)
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'next_due_utc':start}):
            self.s.create('p','c','Daily cron',start,now=start-60,user_approved=True,
                          cron_expression='0 8 * * *',occurrences=None)
        r=self.release(start)
        self.assertEqual((r['next_due_utc'],r['remaining_runs']),(start+86400,INDEFINITE))

    def test_large_finite_counts_and_legacy_one_shot(self):
        n=self.create(1500,60)
        r=self.release(110)
        self.assertEqual(r['remaining_runs'],1499)
        with self.assertRaises(ValueError):
            self.s.create('p','c','No cadence',120,now=100,user_approved=True,occurrences=None)
        from deepthort_local.scheduled_tasks_dialog import remaining_label
        self.assertEqual(remaining_label(-1),'Until cancelled')
        self.assertEqual(remaining_label(1499),'1499')


    def test_pause_edit_resume_preserves_history_and_scope(self):
        n=self.create(None,60)
        first=self.release(110);self.respond(first)
        self.assertFalse(self.s.pause(n,'other','c',now=111))
        self.assertTrue(self.s.pause(n,'p','c',now=111))
        self.s=ScheduledTasks(ConversationStore(self.path))
        self.assertIsNone(self.release(170))
        self.assertFalse(self.s.edit(n,'other','c','new',230,now=180,user_approved=True))
        with self.assertRaises(ValueError):self.s.edit(n,'p','c','new',230,now=180)
        self.assertTrue(self.s.edit(n,'p','c','New prompt',230,now=180,user_approved=True))
        self.assertEqual(self.c.get(first['request_id'])['prompt'],'Check the report.')
        self.assertIsNone(self.release(230))
        self.assertTrue(self.s.resume(n,'p','c',now=230))
        next_run=self.release(230)
        self.assertEqual(self.c.get(next_run['request_id'])['prompt'],'New prompt')
        self.assertEqual(next_run['next_due_utc'],290)
        self.assertEqual(len(self.s.occurrences(n,'p','c')),2)

    def test_failure_requires_reconciliation_and_never_replays_previous(self):
        n=self.create(None,60)
        first=self.release(110);self.respond(first,'failed')
        self.assertIsNone(self.release(170))
        self.assertEqual(self.s.rows('p','c')[0]['pause_reason'],'previous_request_failed')
        with self.assertRaisesRegex(ValueError,'acknowledge'):self.s.resume(n,'p','c',now=170)
        self.assertTrue(self.s.resume(n,'p','c',now=170,acknowledge_failure=True))
        second=self.release(170)
        self.assertNotEqual(first['request_id'],second['request_id'])
        self.assertEqual(self.c.get(first['request_id'])['state'],'failed')
        self.assertIsNone(self.release(230))
        self.respond(second,'cancelled')
        self.assertIsNone(self.release(230))
        self.assertEqual(self.s.rows('p','c')[0]['pause_reason'],'previous_request_cancelled')

    def test_cancel_paused_schedule_and_edit_avoids_duplicate_due(self):
        n=self.create(None,60)
        first=self.release(110);self.respond(first)
        self.assertTrue(self.s.pause(n,'p','c',now=111))
        with self.assertRaises(ValueError):self.s.edit(n,'p','c','new',110,now=100,user_approved=True)
        self.assertTrue(self.s.cancel(n,'p','c',now=112))
        self.assertFalse(self.s.resume(n,'p','c',now=113))
        self.assertIsNone(self.release(1000))
