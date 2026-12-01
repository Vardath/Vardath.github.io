"""Dependency-only install planning using the existing private runtime downloader."""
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
    if not runtime_ready:
        return [('download_model.py',('--runtime-only',),'Private OpenVINO runtime and pinned dependencies (no model downloads)')]
    # Explicit button intentionally retries even a matching aggregate receipt:
    # the optional lexical dataset may still be missing, and the user may
    # request repair/reverification without touching model weights.
    return [('download_model.py',('--intelligence-only',),'Pinned intelligence dependencies and local lexical data')]
