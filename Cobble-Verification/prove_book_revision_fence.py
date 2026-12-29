"""Ordered coverage and refusal to publish results from superseded file bytes."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

archive, receipt = (Path(arg).resolve() for arg in sys.argv[1:])
sys.path.insert(0,str(archive))
from cobble.document_index import DocumentChanged, DocumentIndex
from cobble.reception import Reception
from cobble.state import State


with TemporaryDirectory(prefix='cobble-book-revision-') as tmp:
    root=Path(tmp).resolve()
    state=State(root/'cobble.sqlite')
    project,chat=str(root),'main'
    name='Manual.md'
    total=1300
    original=''.join(f'## Entry {i}\nSample serial number {i}.\n' for i in range(1,total+1)).encode()
    source=root/name
    source.write_bytes(original)
    (root/'Companion.md').write_text('## Seed\nSample serial number 817.',encoding='utf-8')
    index=DocumentIndex(state,project,chat,root)
    reference=index.index(name)
    assert reference['passages']==total
    assert reference['sha256']==sha256(original).hexdigest()
    seen=[]
    for after in range(0,total,23):
        reopened=DocumentIndex(state,project,chat,root)
        batch=reopened.ordered_passages(name,reference['sha256'],expected_count=total,after=after,limit=23)
        for row in batch:
            assert f"Sample serial number {row['part']}." in row['body']
            assert row['heading']==f"Entry {row['part']}" and row['sha256']==reference['sha256']
            seen.append(row['part'])
    assert seen==list(range(1,total+1))
    index.assert_revision(name,reference['sha256'])

    class ControlledModel:
        def answer(self, frames, question, *, documents):
            assert {row['name'] for row in documents}=={name,'Companion.md'}
            source.write_text('## Replacement\nSample serial number changed.',encoding='utf-8')
            DocumentIndex(state,project,chat,root).index(name)
            return 'Stale comparison should not be published.'

    chat_front=Reception(state,project,chat,ControlledModel(),documents=index)
    try:
        result=chat_front.submit('Compare books "Manual.md" and "Companion.md": What sample serial numbers appear?').result(10)
        assert 'Manual.md changed while I was reading it' in result,result
        assert 'Stale comparison' not in result and 'Passages consulted' not in result,result
        assert not state.list_work(project,chat)
    finally:
        chat_front.close()
    try:
        index.ordered_passages(name,reference['sha256'],expected_count=total,after=1000,limit=16)
    except DocumentChanged:
        pass
    else:
        raise AssertionError('Resumed scan silently consumed revised file passages')

proof=dict(platform=sys.platform, ordered_passages_reopened=total,
           old_revision_resume_refused=True, stale_model_result_not_published=True,
           model_used_controlled_test_boundary=True, whole_book_comprehension_verified=False,
           app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))
