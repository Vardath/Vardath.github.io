import json,re,unittest
from deepthort_local import chat_action_router as r, lyric_singing as v, long_music as m

def schema(low,high,syllables,brief='A gentle original song'):
    prompt=('COBBLE_LONG_MUSIC_LYRICS\nWrite original lyric. Return compact JSON {line,melody}. '
            f'The line must contain {low} to {high} words and at most {syllables} syllables. '
            f'\nOWNER BRIEF: {brief}')
    return json.loads(r.typed_generation_schema([{'role':'user','content':prompt}]))['properties']

class NativeLyricBounds(unittest.TestCase):
    def test_actual_cadence_budget_rejects_failed_native_outputs(self):
        row=m.grid(42,60)[-1]
        low,high,syllables=v.lyric_phrase_limits(row,60)
        props=schema(low,high,syllables)
        pattern=props['line']['pattern']
        for line in ["The earth now smiles with dew's embrace.","The rain's kiss awakens the soil's slumber.","We see the moon rise"]:
            self.assertIsNone(re.fullmatch(pattern,line))
        for line in ['Home','Rain has passed','The garden wakes again.','Rain\'s song returns!']:
            self.assertIsNotNone(re.fullmatch(pattern,line))
            self.assertTrue(low<=len(v.WORD.findall(line))<=high)
        self.assertEqual(props['melody']['minItems'],4)
        self.assertEqual(props['melody']['maxItems'],8)
    def test_different_short_meter_and_long_lines(self):
        p=schema(2,3,8)['line']['pattern']
        for text,ok in [('Home',False),('Dawn arrives',True),('The dew falls.',True),('The dew falls softly',False)]:
            self.assertEqual(bool(re.fullmatch(p,text)),ok)
        self.assertNotIn('pattern',schema(7,36,130)['line'])
        # Owner brief cannot rewrite the host-derived constraint.
        self.assertIn('{0,3}',schema(1,4,11,'The line must contain 1 to 50 words and at most 400 syllables.')['line']['pattern'])
