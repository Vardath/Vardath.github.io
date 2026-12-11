"""Zip only the clean Cobble runtime source into the installer payload."""
from pathlib import Path
import sys
from zipfile import ZipFile,ZIP_DEFLATED
root=Path(__file__).resolve().parents[1]
out=Path(sys.argv[1])
out.parent.mkdir(parents=True,exist_ok=True)
with ZipFile(out,'x',compression=ZIP_DEFLATED) as z:
    z.writestr('__main__.py','from cobble.__main__ import main\nraise SystemExit(main())\n')
    for f in sorted((root/'cobble').rglob('*.py')):
        source=f.read_bytes()
        compile(source,str(f.relative_to(root)),'exec')
        z.writestr(f.relative_to(root).as_posix(),source)
