"""Interrupt only the work actually identified by ordinary stop requests."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cobble.reception import Reception
from cobble.state import State


class ConversationalStop(unittest.TestCase):
    def setUp(self):
        workspace=self.enterContext(TemporaryDirectory())
        self.state=State(Path(workspace)/'state.sqlite')
        self.front=Reception(self.state,'project','main',None)
        self.addCleanup(self.front.close)

    def job(self,chat='main',running=False):
        ident=self.state.register_work('project',chat,'Build a test output.',1)
        lease=self.state.claim_work(ident) if running else None
        return ident,lease

    def current(self,ident,chat='main'):
        return self.state.latest_work('project',chat,ident)['state']

    def say(self,request):
        return self.front.submit(request).result(timeout=2)

    def test_bare_stop_interrupts_running_job_not_later_queue_or_another_chat(self):
        token,lease=self.job(running=True)
        queued,_=self.job()
        private,_=self.job('other',running=True)
        self.assertIn(f'Cancelled job #{token}',self.say('Stop.'))
        self.assertEqual(self.current(token),'cancelled')
        self.assertEqual(self.current(queued),'queued')
        self.assertEqual(self.current(private,'other'),'running')
        self.assertFalse(self.state.publish_work(token,lease,lambda:self.fail('stopped work published')))
        self.assertEqual(len(self.state.list_work('project','main')),2)

    def test_stop_current_job_does_not_guess_between_two_running_jobs(self):
        a,_=self.job(running=True)
        b,_=self.job(running=True)
        queued,_=self.job()
        answer=self.say('Please stop the current job.')
        self.assertIn('Nothing was stopped',answer)
        self.assertIn(f'#{a} (running)',answer)
        self.assertIn(f'#{b} (running)',answer)
        self.assertEqual([self.current(q) for q in (a,b,queued)],['running','running','queued'])
        self.assertIn(f'Cancelled job #{a}',self.say(f'Cancel job #{a}.'))
        self.assertEqual(self.current(b),'running')

    def test_quoted_and_question_only_stop_are_not_commands(self):
        token,_=self.job(running=True)
        for message in ('“Stop.”', 'Stop?', 'Should you stop the current job?','Do not stop.'):
            self.say(message)
            self.assertEqual(self.current(token),'running')
