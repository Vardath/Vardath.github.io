from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from cobble.state import State
from cobble.scheduled import LocalReminders,timed_reminder

class Scheduled(unittest.TestCase):
    def test_reopened_local_due_reminder_is_delivered_exactly_once(self):
        with TemporaryDirectory() as root:
            database=Path(root)/'state.sqlite'
            service=LocalReminders(State(database),'local','main')
            request='Remind me to check the Windows test at 2026-12-13 07:30 AEST.'
            body,when=timed_reminder(request)
            expected=datetime(2026,12,12,21,30,tzinfo=timezone.utc).timestamp()
            self.assertEqual(when.timestamp(),expected)
            self.assertIn('Reminder saved',service.enqueue(request,clock=lambda:expected-1))
            self.assertEqual(service.dispatch(clock=lambda:expected-1),())
            reopened=LocalReminders(State(database),'local','main')
            self.assertEqual(reopened.dispatch(clock=lambda:expected),('Reminder: '+body,))
            self.assertEqual(service.dispatch(clock=lambda:expected+10),())
            self.assertIn('Reminder:',State(database).history('local','main')[-1]['response'])
            self.assertEqual(LocalReminders(State(database),'other','main').dispatch(clock=lambda:expected),())

    def test_no_guessed_timezone_or_late_creation(self):
        self.assertIsNone(timed_reminder('Remind me to call at 2026-12-13 07:30'))
        with TemporaryDirectory() as path:
            service=LocalReminders(State(Path(path)/'state.sqlite'),'p','c')
            self.assertIn('already passed',service.enqueue('Remind me to test at 2026-01-01 00:00 UTC',
                                                           clock=lambda:2_000_000_000))

    def test_recurrence_reopens_exactly_once_with_month_end_and_pause(self):
        from cobble.scheduled import recurring_reminder,occurrence
        with TemporaryDirectory() as path:
            db=Path(path)/'state.sqlite'
            service=LocalReminders(State(db),'A','main')
            text='Remind me to check the build every month starting 2027-01-31 07:30 AEST.'
            body,kind,anchor=recurring_reminder(text)
            self.assertIn('#1 saved',service.enqueue(text,clock=lambda:anchor.timestamp()-1))
            march=occurrence(anchor,kind,2)
            self.assertEqual(march.day,31)
            self.assertEqual(occurrence(anchor,kind,1).day,28)
            reopened=LocalReminders(State(db),'A','main')
            self.assertEqual(reopened.dispatch(clock=lambda:march.timestamp()),('Reminder: '+body,)*3)
            self.assertEqual(service.dispatch(clock=lambda:march.timestamp()),())
            self.assertIn('paused',service.enqueue('pause recurring reminder #1.',clock=lambda:march.timestamp()))
            july=occurrence(anchor,kind,6)
            self.assertEqual(service.dispatch(clock=lambda:july.timestamp()),())
            self.assertIn('active',service.enqueue('resume recurring reminder #1.',clock=lambda:july.timestamp()))
            self.assertEqual(service.dispatch(clock=lambda:july.timestamp()),())
            august=occurrence(anchor,kind,7)
            self.assertEqual(service.dispatch(clock=lambda:august.timestamp()),('Reminder: '+body,))
            with State(db).db() as conn:
                self.assertEqual([r['ordinal'] for r in conn.execute(
                    'SELECT ordinal FROM recurring_reminder_occurrences ORDER BY ordinal')],[0,1,2,7])

    def test_recurring_file_check_reads_current_file_without_inventing_missed_observations(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            project=root/'workspace'
            project.mkdir()
            path=project/'progress.csv'
            path.write_text('first',encoding='ascii')
            database=root/'state.sqlite'
            service=LocalReminders(State(database),'project','main',workspace=project)
            start=datetime(2027,1,2,tzinfo=timezone.utc).timestamp()
            syntax='Check local file "{}" every day starting 2027-01-02 00:00 UTC.'
            self.assertIn('No file check',service.enqueue(syntax.format('../outside.txt'),clock=lambda:start-1))
            self.assertIn('No file check',service.enqueue(syntax.format('NUL.txt'),clock=lambda:start-1))
            self.assertIn('file check #1 saved',service.enqueue(syntax.format('progress.csv'),clock=lambda:start-1))
            self.assertEqual(service.dispatch(clock=lambda:start-1),())
            other=LocalReminders(State(database),'other','main',workspace=project)
            self.assertEqual(other.dispatch(clock=lambda:start),())
            self.assertIn('No matching',other.enqueue('Cancel recurring file check #1.'))
            self.assertIn('No matching',service.enqueue('Cancel recurring reminder #1.'))
            reopened=LocalReminders(State(database),'project','main',workspace=project)
            self.assertIn('5 bytes',reopened.dispatch(clock=lambda:start)[0])
            self.assertEqual(service.dispatch(clock=lambda:start+20),())
            path.write_text('second case',encoding='ascii')
            catch_up=start+86400*4
            output=reopened.dispatch(clock=lambda:catch_up)
            self.assertEqual(len(output),1)
            self.assertIn('11 bytes',output[0])
            self.assertEqual(service.dispatch(clock=lambda:catch_up+20),())
            self.assertIn('paused',reopened.enqueue('Pause recurring file check #1.',clock=lambda:catch_up))
            self.assertEqual(reopened.dispatch(clock=lambda:catch_up+86400),())
            self.assertIn('active',reopened.enqueue('Resume recurring file check #1.',clock=lambda:catch_up+86400))
            path.unlink()
            self.assertIn('is missing',reopened.dispatch(clock=lambda:catch_up+86400*2)[0])
            self.assertIn('cancelled',reopened.enqueue('Cancel recurring file check #1.'))
            self.assertEqual(reopened.dispatch(clock=lambda:catch_up+86400*3),())
            with State(database).db() as conn:
                self.assertEqual([r['ordinal'] for r in conn.execute(
                    'SELECT ordinal FROM recurring_reminder_occurrences ORDER BY ordinal')],[0,4,6])
                self.assertEqual(conn.execute("SELECT count(*) FROM chats WHERE request='Scheduled file check'").fetchone()[0],3)
