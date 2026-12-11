from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from cobble.reception import Reception
from cobble.state import State

class Memory(unittest.TestCase):
    def test_lanes_keep_verbatim_owner_reference_and_never_guess(self):
        with TemporaryDirectory() as name:
            folder=Path(name)
            state=State(folder/'state.sqlite')
            class Model:
                def answer(self,history,question,memories=()):
                    return '|'.join(row['body'] for row in memories)
            app=Reception(state,'project','chat',Model())
            try:
                self.assertIn('long-term',app.submit('Remember that the spruce artwork uses silver trim.').result())
                self.assertIn('active',app.submit('Remember for this chat the spruce preview resolution is 720p.').result())
                token=state.add_chat('private','chat','The spruce artwork is a different project.')
                state.remember('private','chat',token,'The spruce artwork is a different project.',lane='long_term')
                answer=app.submit('What did I say about spruce artwork?').result()
                self.assertIn('silver trim',answer)
                self.assertIn('720p',answer)
                self.assertNotIn('different project',answer)
                after=State(folder/'state.sqlite')
                self.assertEqual(after.recalled('project','chat','Quartz benchmark',lane='long_term'),())
                with self.assertRaises(ValueError):
                    after.remember('project','chat',token,'The spruce artwork is a different project.',lane='long_term')
            finally:
                app.close()
