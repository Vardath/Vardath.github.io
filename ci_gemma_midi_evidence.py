"""Independent fixture oracle for the original native creative worker's MIDI output."""
from hashlib import sha256
from pathlib import Path

from deepthort_local.creative_profile import REVISION

BRIEF='Produce MIDI at exactly 100 BPM: four quarter notes, MIDI pitches 60, 62, 64, 65 in this order. No additional notes.'
SCOPE='installed-gemma-midi-proof'
# Standalone Standard MIDI file oracle: one format-0 track, 480 ticks per
# quarter, 600,000 microseconds per quarter, four 480-tick notes, then EOT.
EXPECTED=bytes.fromhex(
    '4d546864 00000006 0000 0001 01e0 4d54726b 00000032'
    '00ff51030927c0 00c000'
    '00903c50 8360 803c00'
    '00903e50 8360 803e00'
    '00904050 8360 804000'
    '00904150 8360 804100'
    '00ff2f00'
)


def verify(folder, receipt, *, scope=SCOPE, brief=BRIEF):
    if (receipt.get('revision')!=REVISION or receipt.get('kind')!='midi'
            or receipt.get('scope')!=scope or receipt.get('artifact')!='score.mid'
            or receipt.get('assigned_role')!='multimedia'
            or receipt.get('status')!='artifact_created'
            or receipt.get('native_inference_verified') is not True
            or receipt.get('project_publication_authorized') is not False
            or type(receipt.get('pid')) is not int or receipt['pid']<=0
            or receipt.get('brief_sha256')!=sha256(brief.encode('utf-8')).hexdigest()):
        raise ValueError('Native multimedia run lacks the exact requested task identity')
    artifact=Path(folder)/'score.mid'
    if artifact.is_symlink():
        raise ValueError('Expected an owned artifact')
    with artifact.open('rb') as fp:
        actual=fp.read(len(EXPECTED)+1)
    digest=sha256(actual).hexdigest()
    if (actual!=EXPECTED or receipt.get('sha256')!=digest
            or receipt.get('notes')!=4 or receipt.get('bpm')!=100):
        raise ValueError('Installed Gemma did not produce the exact independently checked MIDI')
    return {'model_revision':REVISION,'worker_pid':receipt['pid'],'artifact_sha256':digest,
            'native_midi_verified':True,'full_team_concurrency_verified':False,'whole_release_verified':False}
