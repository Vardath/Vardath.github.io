from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from cobble import tool_setup


def fixture():
    data=BytesIO()
    with ZipFile(data,'w') as archive:
        archive.writestr('../../not-a-tool.txt',b'ignore')
        for name in tool_setup.NAMES:
            archive.writestr(tool_setup.ARCHIVE_PREFIX+name,('native-fixture:'+name).encode())
    return data.getvalue()


class VideoTools(TestCase):
    def test_installs_only_the_two_exact_entries_and_is_idempotent(self):
        payload=fixture()
        with TemporaryDirectory() as directory, patch.object(tool_setup,'FFMPEG_SHA256',sha256(payload).hexdigest()):
            root=Path(directory)
            requests=[]
            def download(url):
                requests.append(url)
                return BytesIO(payload)
            result=tool_setup.install_video_tools(root,download)
            self.assertEqual(set(result),{'ffmpeg','ffprobe'})
            self.assertEqual(result['ffmpeg'].read_bytes(),b'native-fixture:ffmpeg.exe')
            self.assertFalse(list(root.rglob('not-a-tool.txt')))
            self.assertEqual(tool_setup.install_video_tools(root,download),result)
            self.assertEqual(requests,[tool_setup.FFMPEG_URL])

    def test_wrong_digest_never_publishes_an_executable(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            with self.assertRaisesRegex(ValueError,'pinned SHA-256'):
                tool_setup.install_video_tools(root,lambda url:BytesIO(fixture()))
            self.assertFalse(list(root.rglob('*.exe')))
            self.assertEqual(tool_setup.installed_video_tools(root),{})
