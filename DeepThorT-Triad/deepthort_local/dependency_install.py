"""Dependency-only planning using existing native and desktop Python environments."""
import json
from pathlib import Path
from .triad_profiles import ROOT,RUNTIME_VERSION,runtime_path

def dependency_install_plan(root=ROOT):
    root=Path(root)
    try:
        receipt=json.loads((root/'runtime/openvino-verified.json').read_text('utf-8'))
        runtime_ready=runtime_path(root).is_file() and receipt.get('version')==RUNTIME_VERSION
    except (OSError,ValueError,TypeError,AttributeError):
        runtime_ready=False
    native=('download_model.py',('--intelligence-only',),'Pinned intelligence dependencies and local lexical data') if runtime_ready else (
        'download_model.py',('--runtime-only',),'Private OpenVINO runtime and pinned dependencies (no model downloads)')
    # These existing capabilities import packages in desktop Python, not in
    # the OpenVINO environment. Do not provision weights or unrelated tools.
    return [native,('install_desktop_dependencies.py',(),'PDF, spreadsheet and presentation dependencies (desktop Python)')]
