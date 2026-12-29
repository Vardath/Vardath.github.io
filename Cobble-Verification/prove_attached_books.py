"""Index chosen project documents and reopen only their chat's attachment scope."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,receipt=(Path(value).resolve() for value in sys.argv[1:])
sys.path.insert(0,str(archive))
from cobble.document_index import DocumentIndex
from cobble.reception import Reception
from cobble.state import State

with TemporaryDirectory(prefix='cobble-attached-books-') as temp:
    root=Path(temp).resolve()
    project=root/'project'
    project.mkdir()
    outer=root/'private.md'
    outer.write_text('# Schedules\nThe compass is not in this project.',encoding='utf-8')
    first=project/'Atlas.md'
    second=project/'Log.md'
    third=project/'Hidden.md'
    for file,text in ((first,'The route uses the spruce bridge.'),(second,'The route uses the cedar ferry.'),
                      (third,'The route uses the private signal.')):
        file.write_text(f'# Routes\n{text}',encoding='utf-8')
    state=State(root/'state.sqlite')
    index=DocumentIndex(state,str(project),'main',project)
    reception=Reception(state,str(project),'main',None,documents=index)
    try:
        response=reception.attach_documents((first,outer)).result(timeout=8)
        assert 'did not change' in response and index.attached()==(),response
        assert index.search('spruce')==(), 'An invalid selection read the first book before validating the other path'
        assert 'Atlas.md, Log.md' in reception.attach_documents((first,second)).result(timeout=8)
        index.index(third.name)
    finally:
        reception.close()

    def ask(chat,question):
        run=subprocess.run([sys.executable,'-I',str(archive),'--state',str(state.filename),
                            '--workspace',str(project),'--chat',chat,'--ask',question],
                           capture_output=True,encoding='utf-8',check=True,timeout=40)
        return json.loads(run.stdout)['response']

    notes=ask('main','List the attached books.')
    assert 'Atlas.md' in notes and 'Log.md' in notes and 'Hidden.md' not in notes,notes
    compare=ask('main','Compare the attached books: What route is used?')
    assert 'spruce bridge' in compare and 'cedar ferry' in compare and 'private signal' not in compare,compare
    other=ask('second','Compare the attached books: What route is used?')
    assert 'Attach at least two' in other and 'spruce' not in other,other
    assert not state.list_work(str(project),'main')

data=dict(platform=sys.platform, chosen_document_collection_survives_restart=True,
          unselected_indexed_file_not_in_attachment_scope=True, outside_project_selection_refused_before_read=True,
          different_conversation_cannot_reuse_attachments=True, real_chat_model_used=False,
          app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(data,indent=2),encoding='utf-8')
print(json.dumps(data))
