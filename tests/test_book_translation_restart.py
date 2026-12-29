"""Disposable generated text; force-exit between real client SQLite exchanges."""
import hashlib
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from deepthort_local.book_library import BookLibrary, run_turn
from deepthort_local.book_translation import _fragments
from deepthort_local.client import LocalModelClient, MODEL_ID

def worker(root, hold):
    class ScriptedOpener:
        def open(self, request, timeout=None):
            packet = json.loads(request.data)
            assert request.full_url == 'http://127.0.0.1:8765/v1/chat/completions'
            prompt = packet['messages'][-1]['content']
            if prompt.startswith('COBBLE_BOOK_TRANSLATION_NAMES\n'):
                return StringIO(json.dumps({'model':MODEL_ID,'triad_role':packet['triad_role'],
                    'choices':[{'message':{'content':'{"names":[]}'},'finish_reason':'stop'}]}))
            source = json.loads(prompt.split('TRANSLATION INPUT:\n', 1)[1])['source']
            with (root / 'dispatch.jsonl').open('a', encoding='utf8') as f:
                f.write(json.dumps(source) + '\n')
            if hold and source.startswith('SECOND'):
                (root / 'at_second').touch()
                time.sleep(90)
                raise AssertionError('parent did not kill')
            output = json.dumps({'status':'draft','draft':'Fixture '+source[:9],'note':''})
            return StringIO(json.dumps({'model':MODEL_ID, 'triad_role':packet['triad_role'],
                'choices':[{'message':{'content':output},'finish_reason':'stop'}]}))
    with patch('deepthort_local.client.local_opener', ScriptedOpener):
        client = LocalModelClient(root/'model.sqlite3', timeout=None)
        print(run_turn(root/'books.sqlite3',client,'fixture','Translate this book into French',
            [str(root/'source.txt')], lambda:False, lambda _:None), flush=True)

def probe(root):
    source = root/'source.txt'
    source.write_text('FIRST ' + 'a'*414 + 'SECOND ' + 'b'*83, encoding='utf8')
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    library = BookLibrary(root/'books.sqlite3')
    library.ingest('fixture', source)
    fragments = [s for b in library.batches('fixture') for row in b for _,_,s in _fragments(row['body'])]
    assert len(fragments) == 2 and fragments[1].startswith('SECOND'), fragments
    child = subprocess.Popen([sys.executable, "-m", "tests.test_book_translation_restart", str(root), 'hold'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stage_dir = root/'book-translation-drafts'
    try:
        stop = time.monotonic() + 30
        while not (root/'at_second').exists() and child.poll() is None and time.monotonic() < stop:
            time.sleep(.02)
        if not (root/'at_second').exists():
            raise RuntimeError('No second dispatch: '+str(child.poll()))
        assert len(list(stage_dir.glob('.translation-v2-*.tmp'))) == 1
        assert not list(stage_dir.glob('*.html'))
    finally:
        if child.poll() is None:
            child.kill()
        child.communicate(timeout=8)
    resumed = subprocess.run([sys.executable, "-m", "tests.test_book_translation_restart", str(root), 'resume'], check=True,
                             capture_output=True, text=True, timeout=30)
    assert 'untranslated: 0' in resumed.stdout, resumed.stdout
    assert [json.loads(l) for l in (root/'dispatch.jsonl').read_text(encoding='utf8').splitlines()] == [*fragments, fragments[1]]
    reports = list(stage_dir.glob('*.html'))
    assert len(reports) == 1 and not list(stage_dir.glob('*.tmp'))
    report = reports[0].read_text(encoding='utf8')
    assert report.count('<article id=') == 2 and report.count(digest) == 2
    assert report.index(fragments[0]) < report.index(fragments[1])
    assert hashlib.sha256(source.read_bytes()).hexdigest() == digest

class TranslationRestartTests(unittest.TestCase):
    def test_restart_replays_only_the_interrupted_passage(self):
        with TemporaryDirectory(prefix='cobble-translation-fixture-') as tmp:
            probe(Path(tmp))


if __name__ == '__main__':
    worker(Path(sys.argv[1]), sys.argv[2] == 'hold')
