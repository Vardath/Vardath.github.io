"""Stage the exact reviewed Windows native crypto and document wheels, not a network install."""
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
import subprocess, sys, shutil, zipfile, stat

from .desktop_runtime_payload import identity, relative_member

WHEELS={
 'cryptography-51.0.1-cp311-abi3-win_amd64.whl':'4cff43c6fde29acf0466adca952a9be5832e08fc4486d2e2bc500578b15c4854',
 'cffi-2.1.1-cp312-cp312-win_amd64.whl':'f53e442b08449d42821fa4a4fba000095af9f62742a500f978a9f557ec44339a',
 'pycparser-3.12-py3-none-any.whl':'a076f3f489b39b43ed13563a1dafe42447445bec2e294154ec5c57fcdda4c85e',
 'pypdf-7.1.1-py3-none-any.whl':'04c5680d4b4cfa04ab505b09393fc949860c34a4dad6565284d11a2f5c3ce8b1',
 'reportlab-4.4.10-py3-none-any.whl':'5abc815746ae2bc44e7ff25db96814f921349ca814c992c7eac3c26029bf7c24',
 'pillow-11.3.0-cp312-cp312-win_amd64.whl':'a6444696fce635783440b7f7a9fc24b3ad10a9ea3f0ab66c5905be1c19ccf17d',
 'charset_normalizer-3.4.4-cp312-cp312-win_amd64.whl':'a79cfe37875f822425b89a82333404539ae63dbdddf97f84dcbc3d339aae9525',
}
SMOKE="""import cryptography,cffi,pycparser,ssl
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
assert (cryptography.__version__,cffi.__version__,pycparser.__version__)==('51.0.1','2.1.1','3.12')
key=ec.generate_private_key(ec.SECP256R1())
data=b'Cobble mobile installed runtime proof'
key.public_key().verify(key.sign(data,ec.ECDSA(hashes.SHA256())),data,ec.ECDSA(hashes.SHA256()))
import io,pypdf,reportlab,PIL,charset_normalizer
from reportlab.pdfgen.canvas import Canvas
from pypdf import PdfReader
assert (pypdf.__version__,reportlab.Version,PIL.__version__,charset_normalizer.__version__)==('7.1.1','4.4.10','11.3.0','3.4.4')
stream=io.BytesIO()
c=Canvas(stream);c.drawString(72,720,'Cobble document runtime proof');c.save()
assert PdfReader(io.BytesIO(stream.getvalue())).pages[0].extract_text().strip()=='Cobble document runtime proof'

"""
def stage_mobile_wheels(wheelhouse,runtime):
    wheelhouse=Path(wheelhouse)
    runtime=Path(runtime)
    if wheelhouse.is_symlink() or not wheelhouse.is_dir():raise ValueError('Wheelhouse missing')
    if {p.name for p in wheelhouse.iterdir()}!=set(WHEELS):raise ValueError('Unexpected mobile wheelhouse contents')
    target=runtime/'Lib'/'site-packages'
    if not target.is_dir() or target.is_symlink():raise ValueError('Portable site-packages missing')
    for name,digest in WHEELS.items():
        path=wheelhouse/name
        if path.is_symlink() or not path.is_file() or identity(path)!=digest:raise ValueError('Unexpected mobile wheel hash: '+name)
    # Pip understands the wheel .data scheme and writes distribution receipts.
    # Use the build runner's Python, not an unverified downloaded installer or executable.
    lock=Path(__file__).resolve().parents[1]/'requirements-mobile-windows.txt'
    with TemporaryDirectory(prefix='.mobile-wheels-',dir=runtime.parent) as tmp:
        isolated=Path(tmp)/'packages'
        subprocess.run([sys.executable,'-I','-m','pip','--isolated','install','--no-index','--find-links',
            str(wheelhouse.resolve()),'--require-hashes','--no-deps','--no-compile','--only-binary=:all:',
            '--target',str(isolated),'-r',str(lock)],check=True,timeout=180)
        existing={p.relative_to(target).as_posix().casefold() for p in target.rglob('*') if p.is_file()}
        for p in isolated.rglob('*'):
            rel=p.relative_to(isolated)
            relative_member('python/Lib/site-packages/'+rel.as_posix())
            if p.is_symlink():raise ValueError('Unexpected wheel symlink')
            if p.is_file():
                if rel.as_posix().casefold() in existing:raise ValueError('Wheel conflicts with bundled runtime')
                dest=target/rel
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(p,dest)
                existing.add(rel.as_posix().casefold())
    subprocess.run([str(runtime/'python.exe'),'-I','-B','-c',SMOKE],check=True,timeout=60)
    return {'wheel_sha256':dict(WHEELS),'runtime_crypto_verified':True,'runtime_document_pdf_verified':True}

