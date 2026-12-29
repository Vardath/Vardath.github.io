import hashlib,tempfile,unittest
from pathlib import Path
from deepthort_local import music_structure_audit as audit,musical_arrangement as arrangement

class MusicalFormTests(unittest.TestCase):
    def score(self,shift=0,rhythm=False):
        notes=[[0,120,60+shift,80],[120 if not rhythm else 180,120,64+shift,70],[240,240,67+shift,90]]
        return {'bpm':120,'parts':[{'name':'Lead','program':0,'notes':notes}]}

    def test_transpose_or_velocity_does_not_count_as_new_shape(self):
        a,b=self.score(),self.score(2)
        b['parts'][0]['notes'][0][3]=110
        x,y=map(audit.score_shapes,(a,b))
        self.assertEqual(x['transposition_invariant'],y['transposition_invariant'])
        self.assertEqual(x['rhythm'],y['rhythm'])
        self.assertNotEqual(x['absolute'],y['absolute'])
        self.assertNotEqual(x['transposition_invariant'],audit.score_shapes(self.score(rhythm=True))['transposition_invariant'])

    def test_actual_midi_form_flags_transposed_repeat_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);rows=[];receipts=[]
            plan={'parts':[{'name':'Lead'}],'sections':[{'name':'Intro','development':'establish','segments':2},
                  {'name':'Ending','development':'resolve','segments':2}]}
            for i in range(1,5):
                row={'index':i};rows.append(row);p=root/f'phrase-{i:04d}';p.mkdir()
                raw=arrangement.midi(self.score(i));(p/'section.mid').write_bytes(raw)
                receipts.append({'grid':row,'midi_sha256':hashlib.sha256(raw).hexdigest()})
            proof=audit.build_audit(root,plan,rows,receipts)
            self.assertEqual(proof['distinct_absolute_pitch_timing_shapes'],4)
            self.assertEqual(proof['distinct_relative_pitch_timing_shapes'],1)
            self.assertEqual(proof['adjacent_same_relative_shape_count'],3)
            self.assertGreaterEqual(len(proof['warnings']),2)
            self.assertEqual(proof['sections'][1]['entry_transition']['new_phrase'],3)
            self.assertFalse(proof['aesthetic_or_listening_quality_verified'])
            (root/'phrase-0004'/'section.mid').write_bytes(b'x'*(arrangement.MAX_BYTES+1))
            with self.assertRaisesRegex(ValueError,'arrangement bound'):audit.build_audit(root,plan,rows,receipts)
            raw=arrangement.midi(self.score(4,True));(root/'phrase-0004'/'section.mid').write_bytes(raw)
            with self.assertRaisesRegex(ValueError,'score changed'):audit.build_audit(root,plan,rows,receipts)
            receipts[-1]['midi_sha256']=hashlib.sha256(raw).hexdigest()
            proof=audit.build_audit(root,plan,rows,receipts)
            self.assertEqual(proof['distinct_relative_pitch_timing_shapes'],2)
            self.assertEqual(proof['distinct_rhythm_shapes'],2)

if __name__=='__main__':unittest.main()
