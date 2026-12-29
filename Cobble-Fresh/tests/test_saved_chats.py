from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from cobble.state import State

class SavedConversations(TestCase):
    def test_list_is_scoped_and_does_not_change_a_running_job(self):
        with TemporaryDirectory() as name:
            s=State(Path(name)/'state.sqlite')
            for scope,chat in [('p','pinned'),('p','current'),('other','private')]:
                idx=s.add_chat(scope,chat,'Saved material.')
                s.finish_chat(idx,'Preserved output.')
            token=s.register_work('p','pinned','Working on another request.',2)
            lease=s.claim_work(token)
            self.assertIsNotNone(lease)
            self.assertEqual([r['chat'] for r in s.conversation_index('p')],['current','pinned'])
            self.assertEqual(s.latest_work('p','pinned',token)['state'],'running')
