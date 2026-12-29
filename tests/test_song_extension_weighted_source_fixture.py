"""Verify original-source replay across the product's weighted/selection paths.
The test material is a basic synthetic interval exercise, not native inference.
"""
import tempfile,unittest
from pathlib import Path
from deepthort_local import long_music as c
from deepthort_local.music_structure_audit import build_audit
from deepthort_local.verified_music.source_binding import canonical,digest,hash_file
from deepthort_local.verified_music.semantic_source import verify_original
from deepthort_local.verified_music.extension_request import Source

class WeightedSourceFixture(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.scope={'id':1,'chat_id':'fixture','project':'fixture','seconds':22,'prompt_sha256':'0'*64}
        self.grid=c.grid(22,120);self.assertEqual(len(self.grid),2)
        self.instrumentation={'title':'Interval exercise fixture','theme':'Basic synthetic intervals','parts':[{'name':'Test tone','program':0,'voice':{'timbre':'sine','gain_db':-6,'pan':0}}]}
        weighted={'sections':[{'name':'Opening','development':'Basic interval exercise','weight':1},{'name':'Answer','development':'Contrasting interval exercise','weight':1}]}
        self.plan=c.allocate_sections(self.instrumentation,weighted,self.grid)
        self.save('Music tempo selection',{'bpm':120});self.save('Music instrumentation',self.instrumentation);self.save('Music allocated arrangement',weighted)
        seed={'parts':[{'name':'Test tone','A':['C4','C#4','D4','D#4'],'B':['C4','C#4','D4','D#4'],'C':['C4','C#4','D4','D#4'],'velocity':65,'rhythm':'quarters'}],'progression':'ABCABCABCA'}
        self.write(self.root/'Music opening seed source.json',{'scope':self.scope,'candidate':seed,'candidate_sha256':digest(canonical(seed).encode()),'approved_score':False})
        used=set();option=c.seed_variations(seed,self.plan,120,self.grid[0],used)[0]
        self.save('Music phrase 1 selection',{'choice':option['id']})
        val=option['score'];raw,spec,h=c.score_from_cells(val,self.plan,120,self.grid[0]);used.add(h)
        rec=[c.render_phrase(self.root,self.grid[0],raw,spec,h,cancelled=lambda:False,stage=lambda _:None,bpm=120)]
        option2=c.variation_candidates(val,val,self.plan,120,self.grid[1],used)[0]
        self.save('Music phrase 2 variation',{'choice':option2['id'],'reason':'fixture'})
        raw,spec,h=c.score_from_cells(option2['score'],self.plan,120,self.grid[1])
        rec.append(c.render_phrase(self.root,self.grid[1],raw,spec,h,cancelled=lambda:False,stage=lambda _:None,bpm=120))
        _,dest=c.assemble(self.root,self.grid,rec,1,22,cancelled=lambda:False,stage=lambda _:None)
        self.write(dest/'music-structure-audit.json',build_audit(self.root,self.plan,self.grid,rec))
        self.source=Source(1,'fixture','fixture',self.plan['title'],'cobble-original',22,digest(canonical(self.scope).encode()),hash_file(dest/'receipt.json'))
    def save(self,name,value):
        self.write(self.root/(name+'.json'),{'identity':{'scope':self.scope,'name':name,'prompt_sha256':'b'*64},'candidate':value,'candidate_sha256':digest(canonical(value).encode()),'review':{'accepted':True,'fixture':True}})
    def write(self,path,value):path.write_bytes(canonical(value).encode('utf8'))
    def test_weighted_source_with_opening_seed_and_later_selection(self):
        evidence,plan,rows,receipts=verify_original(self.root,self.scope,self.source,composer=c,audit_builder=build_audit)
        self.assertTrue(evidence['semantic_musical_audit_verified']);self.assertEqual(plan,self.plan)
        self.assertIn('Music opening seed source',evidence['approval_hashes'])
        self.assertEqual(len(receipts),2)
    def test_forged_selection_rejected(self):
        self.save('Music phrase 2 variation',{'choice':'9999','reason':'fixture'})
        with self.assertRaisesRegex(ValueError,'musical selection'):verify_original(self.root,self.scope,self.source,composer=c,audit_builder=build_audit)
if __name__=='__main__':unittest.main()
