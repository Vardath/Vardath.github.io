"""Exercise the exact download entry point with deterministic interrupted transfers."""
import hashlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.error import HTTPError
import download_model as installer


class Response(io.BytesIO):
    def __init__(self, data, status=200, content_range=None):
        super().__init__(data)
        self.status=status
        self.headers={} if content_range is None else {'Content-Range':content_range}


class PublisherResumeTests(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'openvino_model.bin'
        self.part=self.path.with_suffix('.bin.part')
        self.raw=b'abcdefghij'
        self.meta={'size':len(self.raw),'digest':hashlib.sha256(self.raw).hexdigest()}
        self.gate=Mock()

    def run_download(self, replies):
        with patch.object(installer,'urlopen',side_effect=replies) as net, patch.object(installer.time,'sleep'):
            installer.download('https://example.invalid/model',self.path,self.meta,self.gate)
            return [c.args[0].get_header('Range') for c in net.call_args_list]

    def test_short_response_resumes_exact_suffix(self):
        self.assertEqual(self.run_download([Response(self.raw[:4]),Response(self.raw[4:],206,'bytes 4-9/10')]),[None,'bytes=4-'])
        self.assertEqual(self.path.read_bytes(),self.raw)
        self.assertFalse(self.part.exists())

    def test_range_ignored_restarts_without_duplicate_bytes(self):
        self.assertEqual(self.run_download([Response(self.raw[:4]),Response(self.raw)]),[None,'bytes=4-'])
        self.assertEqual(self.path.read_bytes(),self.raw)

    def test_complete_corrupt_file_restarts_and_verifies(self):
        self.assertEqual(self.run_download([Response(b'x'*10),Response(self.raw)]),[None,None])
        self.assertEqual(self.path.read_bytes(),self.raw)

    def test_wrong_range_never_promoted(self):
        with self.assertRaisesRegex(ValueError,'Content-Range'):
            self.run_download([Response(self.raw[:4]),Response(self.raw[4:],206,'bytes 4-9/11')])
        self.assertFalse(self.path.exists())

    def test_exhausted_retry_keeps_partial_but_never_final(self):
        with self.assertRaisesRegex(ValueError,'three attempts'):
            self.run_download([Response(self.raw[:4]),Response(b'',206,'bytes 4-9/10'),Response(b'',206,'bytes 4-9/10')])
        self.assertFalse(self.path.exists())
        self.assertEqual(self.part.read_bytes(),self.raw[:4])

    def test_auth_rejection_is_not_retried(self):
        fail=HTTPError('https://example.invalid/model',403,'Forbidden',{},None)
        with patch.object(installer,'urlopen',side_effect=fail) as net, self.assertRaises(HTTPError):
            installer.download('https://example.invalid/model',self.path,self.meta,self.gate)
        self.assertEqual(net.call_count,1)
        self.assertFalse(self.path.exists())

    def test_actual_reported_http_504_is_retried(self):
        fail=HTTPError('https://example.invalid/model',504,'Gateway Time-out',{},None)
        self.assertEqual(self.run_download([Response(self.raw[:4]),fail,Response(self.raw[4:],206,'bytes 4-9/10')]),[None,'bytes=4-','bytes=4-'])
        self.assertEqual(self.path.read_bytes(),self.raw)
        self.assertFalse(self.part.exists())

    def test_socket_reset_preserves_previous_complete_blocks(self):
        class Broken(Response):
            def read(self,*args):
                if self.tell():raise ConnectionResetError('synthetic reset')
                return super().read(4)
        self.assertEqual(self.run_download([Broken(self.raw[:4]),Response(self.raw[4:],206,'bytes 4-9/10')]),[None,'bytes=4-'])
        self.assertEqual(self.path.read_bytes(),self.raw)
        self.assertFalse(self.part.exists())

    def test_transient_http_failure_exhaustion_never_publishes(self):
        fail=HTTPError('https://example.invalid/model',504,'Gateway Time-out',{},None)
        with self.assertRaisesRegex(ValueError,'three attempts'):
            self.run_download([Response(self.raw[:4]),fail,fail])
        self.assertEqual(self.part.read_bytes(),self.raw[:4])
        self.assertFalse(self.path.exists())
