from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cobble.media_work import inline_plan, restore_plan
from cobble.state import State


class InlineMediaOrder(unittest.TestCase):
    def test_reserves_same_outputs_across_chats_and_fences_stale_input(self):
        with TemporaryDirectory() as temp:
            root=Path(temp).resolve()
            image=root/'cover.png'
            image.write_bytes(b'byte identity used by the order; decoding is checked at render')
            frozen=inline_plan(root,'10',image.name,'The bridge crossed a quiet brook.','river.mp4')
            same=inline_plan(root,'10',image.name,'Other narration.','RIVER.mp4')
            state=State(root/'jobs.sqlite')
            job=state.register_work(str(root),'main','First video',2,media_input=frozen)
            with self.assertRaisesRegex(ValueError,'reserves'):
                state.register_work(str(root),'other','Second video',2,media_input=same)
            restored=restore_plan(root,frozen)
            self.assertIsNone(restored[0])
            self.assertEqual(restored[1:3],('river-narration.wav','river.mp4'))
            image.write_bytes(b'different revision')
            with self.assertRaisesRegex(ValueError,'changed'):
                restore_plan(root,frozen)
            self.assertEqual(state.latest_work(str(root),'main',job)['state'],'queued')
            self.assertFalse(state.list_work(str(root),'other'))
