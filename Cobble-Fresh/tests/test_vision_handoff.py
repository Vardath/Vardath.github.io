from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic,sleep
from unittest import TestCase
from unittest.mock import patch

from cobble.state import State
from cobble.vision_work import VisualWorker
from cobble.work_receipt import Submitted


class VisionHandoff(TestCase):
    def test_replaced_upstream_image_cannot_be_queued(self):
        with TemporaryDirectory() as folder:
            worker,root,store,identity=self.fixture(folder)
            try:
                (root/'cover.ppm').write_bytes(b'replaced')
                reply=worker.enqueue('Inspect a local image from visual.json.',
                                     verified_inputs={'cover.ppm':identity})
                self.assertIn('upstream verified output',reply)
                self.assertFalse(store.list_work('project','main'))
            finally:
                worker.close()

    def test_mutation_between_dispatch_and_inference_has_no_observation(self):
        with TemporaryDirectory() as folder:
            admission=Lock()
            worker,root,store,identity=self.fixture(folder,admission)
            try:
                with admission:
                    submitted=worker.enqueue('Inspect a local image from visual.json.',
                                             verified_inputs={'cover.ppm':identity})
                    self.assertIsInstance(submitted,Submitted)
                    (root/'cover.ppm').write_bytes(b'changed after dispatch')
                result=self.terminal(store,submitted.work_id)
                self.assertEqual(result['state'],'failed')
                self.assertIn('changed before local inference',result['detail'])
                self.assertFalse((root/'observation.json').exists())
            finally:
                worker.close()

    def test_expected_identity_reaches_model_and_checked_report(self):
        with TemporaryDirectory() as folder:
            worker,root,store,identity=self.fixture(folder)
            try:
                with patch('cobble.vision_work.analyze_image',return_value={'image_sha256':identity,'response':'The blue cover'}) as model:
                    submitted=worker.enqueue('Inspect a local image from visual.json.',
                                             verified_inputs={'cover.ppm':identity})
                    self.assertIsInstance(submitted,Submitted)
                    self.assertEqual(self.terminal(store,submitted.work_id)['state'],'complete')
                    self.assertEqual(model.call_args.kwargs['expected_sha256'],identity)
                self.assertEqual(json.loads((root/'observation.json').read_bytes())['image_sha256'],identity)
            finally:
                worker.close()

    @staticmethod
    def fixture(folder,admission=None):
        root=Path(folder)
        store=State(root/'state.sqlite')
        data=b'P6\n1 1\n255\n\x00\x00\xff'
        (root/'cover.ppm').write_bytes(data)
        (root/'visual.json').write_text(json.dumps(dict(image='cover.ppm',question='What colour?',report='observation.json')))
        return VisualWorker(store,'project','main',root,root,admission),root,store,sha256(data).hexdigest()

    def terminal(self,store,token):
        deadline=monotonic()+8
        while monotonic()<deadline:
            current=store.latest_work('project','main',token)
            if current['state'] in ('failed','complete'):
                return current
            sleep(.01)
        self.fail('Visual worker did not reach a terminal state')
