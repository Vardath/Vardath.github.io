import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch,Mock
from PIL import Image,ImageDraw
from deepthort_local import gemma_inscription as m
from deepthort_local.chat_action_router import actions,prepare_typed,resolve

def photo():
    out=io.BytesIO()
    with Image.new('RGB',(200,100),'white') as im:
        d=ImageDraw.Draw(im);d.polygon([(20,80),(40,10),(60,80)],outline='black',width=5)
        im.save(out,format='PNG')
    return out.getvalue()

class GemmaInscriptionTests(unittest.TestCase):
    def test_exact_snapshot_native_dispatch_and_cleanup(self):
        raw=photo()
        seen=[]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            def fake(folder,cancelled,notify):
                packet=json.loads((folder/'request.json').read_text())
                seen.append(folder)
                self.assertEqual(packet['kind'],'inscription_observation')
                actual=m.load_pixels(folder,packet)
                self.assertEqual(actual,m.pixels(raw)[2])
                return '{"observations":[{"candidates":["△"],"rect":[100,100,300,800]},{"candidates":[],"rect":[350,200,450,400]}]}',17
            result=m.observe(raw,'unknown',root=root,generate=fake)
            self.assertEqual(result['image_sha256'],hashlib.sha256(raw).hexdigest())
            self.assertEqual(result['observations'][0],{'candidates':['△'],'box':[20,10,40,70]})
            self.assertEqual(result['observations'][1]['candidates'],[])
            self.assertFalse(result['native_inference_verified'])
            self.assertFalse(result['translation_verified'])
            self.assertFalse(seen[0].exists())
    def test_known_wrappers_and_invalid_response_recovery(self):
        valid='{"observations":[{"candidates":["triangle"],"rect":[100,100,300,800]}]}'
        wrapped='<|channel>thought uncertain<channel|>\n```json\n'+valid+'\n```<turn|>'
        self.assertEqual(m.parse(wrapped,[200,100]),m.parse(valid,[200,100]))
        prompts=[]
        def generate(prompt):
            prompts.append(prompt)
            return 'not JSON' if len(prompts)==1 else wrapped
        packet={'prompt':'Original image instructions','original':[200,100]}
        self.assertEqual(m.generate_reply(generate,packet),wrapped)
        self.assertEqual(prompts[0],packet['prompt'])
        self.assertTrue(prompts[1].startswith(packet['prompt']))
        with self.assertRaisesRegex(ValueError,'structured validation twice'):
            m.generate_reply(lambda prompt:'not JSON',packet)
        with self.assertRaises(ValueError):
            m.parse('<|channel>thought unfinished',[200,100])
    def test_tampered_pixels_and_malformed_answer_fail(self):
        raw=photo()
        with tempfile.TemporaryDirectory() as tmp:
            def fake(folder,cancelled,notify):
                (folder/'image.rgb').write_bytes(b'bad')
                return '{"observations":[]}',10
            with self.assertRaises(ValueError):m.observe(raw,'',root=tmp,generate=fake)
        for reply in ('{"observations":[{"candidates":["x"],"rect":[0,0,1500,900]}]}',
                      '{"observations":[{"candidates":["x"],"rect":[0,1,0,1]}]}','{"translation":"invented"}'):
            with self.assertRaises(ValueError):m.parse(reply,[200,100])
    def test_geometric_symbol_prompt_and_complete_native_json_fence(self):
        raw=photo()
        original,size,rgb=m.pixels(raw)
        packet=m.make_packet(hashlib.sha256(raw).hexdigest(),original,size,hashlib.sha256(rgb).hexdigest(),'')
        self.assertIn('Geometric symbols count as visible signs',packet['prompt'])
        # A real alternate native VLM returned this exact JSON fence.
        answer='```json\n{"observations":[{"candidates":["triangle"],"rect":[65,100,235,300]},{"candidates":["square"],"rect":[500,100,670,300]}]}\n```'
        rows=m.parse(answer,[480,240])
        self.assertEqual([r['candidates'] for r in rows],[['triangle'],['square']])
        for malformed in ('extra text\n'+answer,answer+'\nextra text',answer[:-3],answer.replace('235','1235'),answer.replace('"observations":','"observations":[],"observations":')):
            with self.assertRaises(ValueError):m.parse(malformed,[480,240])

    def test_jpeg_orientation_and_downsampling_keep_original_coordinates(self):
        out=io.BytesIO()
        with Image.new('RGB',(1600,1200),'white') as im:
            exif=im.getexif();exif[274]=6
            im.save(out,format='JPEG',exif=exif)
        original,size,rgb=m.pixels(out.getvalue())
        self.assertEqual(original,[1200,1600])
        self.assertEqual(size,[768,1024])
        self.assertEqual(len(rgb),768*1024*3)
        self.assertEqual(m.parse('{"observations":[{"candidates":[],"rect":[0,0,1000,1000]}]}',original),
                         [{'candidates':[],'box':[0,0,1200,1600]}])
        with Image.new('RGB',(10,10),'white') as im:
            buf=io.BytesIO();im.save(buf,format='BMP')
        with self.assertRaises(Exception):m.pixels(buf.getvalue())
    def test_cancel_before_worker(self):
        with self.assertRaises(RuntimeError):m.observe(photo(),'',cancelled=lambda:True)
    def test_chat_preparation_and_source_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();(root/'photo.png').write_bytes(photo())
            spec={'image':'photo.png','script_hint':''}
            row=actions()['tool.gemma_inscription'];self.assertEqual(resolve('Observe inscription image')['id'],row['id'])
            model=Mock();model.chat.return_value=json.dumps({'spec':spec,'output':'observed.json'})
            self.assertEqual(prepare_typed(model,'fixture',row,'Observe inscription image photo.png',root,['photo.png'])['spec'],spec)
            (root/'other.png').write_bytes(photo())
            model.chat.return_value=json.dumps({'spec':{'image':'other.png','script_hint':''},'output':'observed.json'})
            with self.assertRaises(ValueError):
                prepare_typed(model,'fixture',row,'Observe inscription image photo.png',root,['photo.png','other.png'])
            (root/'spec.json').write_text(json.dumps(spec))
            plan,details=m.review(root,'spec.json','observed.json')
            self.assertEqual(details['image_dimensions'],[200,100])
            (root/'photo.png').write_bytes(b'edited')
            with self.assertRaises(ValueError):m.execute(root,plan)
            self.assertFalse((root/'observed.json').exists())
if __name__=='__main__':unittest.main()
