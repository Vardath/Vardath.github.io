"""Draw the owner's exact named palette offline in the packaged art workflow."""
from hashlib import sha256
import json
from pathlib import Path
from contextlib import closing
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,receipt=(Path(value).resolve() for value in sys.argv[1:])
sys.path.insert(0,str(archive))
from PIL import Image

with TemporaryDirectory(prefix='cobble-owner-palette-landscape-') as name:
    root=Path(name).resolve()
    # The scratch release does not contain models. The procedural lane must
    # render the exact requested colors, not silently use a generic template.
    scratch_app=root/'Cobble.pyz'
    scratch_app.write_bytes(archive.read_bytes())
    state=root/'project.sqlite'
    command=[sys.executable,'-I',scratch_app,'--state',state,'--workspace',root,'--ask']
    def ask(text):
        output=subprocess.run(command+[text],capture_output=True,encoding='utf-8',check=True,timeout=25)
        return json.loads(output.stdout)['response']
    prompt='Draw a local landscape "sky #193456, ground #17664f, sun #ffc122; sun on the right" as horizon.png.'
    submitted=ask(prompt)
    assert 'Job #1' in submitted and 'your explicit design' in submitted,submitted
    with Image.open(root/'horizon.png') as image:
        image.load()
        assert image.format=='PNG' and image.size==(256,144)
        assert image.getpixel((0,0))==(25,52,86)
        assert image.getpixel((255,143))==(23,102,79)
        assert image.getpixel((192,49))==(255,193,34)
        assert image.getpixel((64,49))==(25,52,86)
    assert 'is complete' in ask('What is the status of job #1?')
    assert 'not overwritten' in ask(prompt)
    free=ask('Draw a landscape "mountains and a waterfall under a pink sky" as freeform.png.')
    assert 'optional local illustration model' in free,free
    assert not (root/'freeform.png').exists()
    with closing(sqlite3.connect(state)) as db:
        assert db.execute('SELECT COUNT(*) FROM work').fetchone()==(1,)
        assert db.execute('SELECT original FROM work').fetchone()==(prompt,)
proof=dict(platform=sys.platform,real_packaged_art_job=True,exact_owner_colors_and_placement_reopened=True,
           work_completed_without_large_model=True,free_form_request_not_misreported=True,
           existing_art_not_overwritten=True,app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
