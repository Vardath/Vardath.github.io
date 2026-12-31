"""Reference retrieval must be stable across independently launched workers."""
import json
import os
import subprocess
import sys
import unittest

class ReferenceOrderTests(unittest.TestCase):
    def test_publisher_shortlists_are_reproducible(self):
        # Mock a small publisher index rather than using acceptance texts.
        # Two groups of 75 tied results compete for the 100-entry shortlist.
        script = r"""
import json,sqlite3
from deepthort_local import translation_reference_classical as c
from deepthort_local import translation_reference_alt as alt, translation_reference_salt as salt, translation_reference_talpco as tal
from unittest.mock import patch
def index(name, a, b, style):
    db=sqlite3.connect(':memory:')
    db.executescript('CREATE TABLE entries(id INTEGER PRIMARY KEY,gloss TEXT); CREATE TABLE forms(term TEXT,id INTEGER); CREATE TABLE mentions(term TEXT,id INTEGER);')
    for i in range(150):
        group='wooden blue chairs' if i<75 else 'metal round tables'
        left=group+' beside the door.'
        right='A translated fixture near the door.'
        if style=='salt':
            row={'partition':'train','usable':{a:True,b:True},'texts':{a:left,b:right},'line':i}
        else:
            row={'source_text':left,'source_id':str(i),'article_url':'https://example.org/fixture','usable':True,'annotations':{}}
            other={'source_text':right,'source_id':str(i),'usable':True,'annotations':{}}
            db.execute('INSERT INTO entries VALUES (?,?)',(1000+i,json.dumps(other)))
            db.execute('INSERT INTO mentions VALUES (?,?)',(('alt-id:' if style=='alt' else 'tal-id:')+b+':'+str(i),1000+i))
        db.execute('INSERT INTO entries VALUES (?,?)',(i,json.dumps(row)))
        for word in group.split():db.execute('INSERT INTO forms VALUES (?,?)',(a+':'+word,i))
    return db
answer=[]
for mod,a,b,style in [(alt,'en','id','alt'),(salt,'eng','lug','salt'),(tal,'en','id','tal')]:
    with patch.object(c,'sources',return_value={mod.NAME:{'revision':'fixture','license':'fixture'}}),patch.object(c,'_open',side_effect=lambda name,root: index(name,a,b,style)):
        hits=mod.examples(a,b,'wooden blue chairs metal round tables beside the door',None,5)
        assert hits,(style,hits)
        answer.append(hits)
print(json.dumps(answer,sort_keys=True))
"""
        outputs = [subprocess.check_output([sys.executable,"-c",script],text=True,timeout=20,
                              env=dict(os.environ,PYTHONHASHSEED=str(seed))) for seed in (1,2,3,42,91)]
        self.assertEqual(len(set(outputs)),1)
        self.assertEqual(len(json.loads(outputs[0])),3)

if __name__=="__main__":
    unittest.main()
