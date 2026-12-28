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

    def test_separated_signs_use_only_original_regions_and_remap_native_proposals(self):
        stream=io.BytesIO()
        with Image.new('RGB',(480,240),'white') as im:
            draw=ImageDraw.Draw(im)
            draw.polygon([(55,175),(115,35),(175,175)],outline='black',width=12)
            draw.rectangle((300,50,420,170),outline='black',width=12)
            im.save(stream,format='PNG')
        raw=stream.getvalue();original,size,rgb=m.pixels(raw)
        packet=m.make_packet(hashlib.sha256(raw).hexdigest(),original,size,hashlib.sha256(rgb).hexdigest(),'')
        boxes=m.separated_regions(rgb,*size);self.assertEqual(len(boxes),2)
        calls=[]
        # No symbol labels from host geometry; return arbitrary fixture model labels.
        def native(prompt,region,w,h):
            self.assertEqual(prompt,m.REGION_PROMPT)
            x,y,r,b=boxes[len(calls)]
            self.assertEqual(region,b''.join(rgb[(j*size[0]+x)*3:(j*size[0]+r)*3] for j in range(y,b)))
            self.assertEqual((w,h),(r-x,b-y))
            calls.append(region)
            return 'native label '+str(len(calls))
        result=m.parse(m.regional_reply(native,packet,rgb),original)
        self.assertEqual([v['candidates'] for v in result],[['native label 1'],['native label 2']])
        self.assertLess(result[0]['box'][0]+result[0]['box'][2],240)
        self.assertGreater(result[1]['box'][0],240)
        self.assertEqual(len(calls),2)
        self.assertEqual(m.pixels(raw)[2],rgb)
        # If a crop model cannot identify anything the host doesn't invent a sign.
        empty=m.regional_reply(lambda *_:'unknown',packet,rgb)
        self.assertEqual([row['candidates'] for row in m.parse(empty,original)],[[],[]])
        malformed=m.regional_reply(lambda *_:'{"malformed": true}',packet,rgb)
        self.assertEqual([row['candidates'] for row in m.parse(malformed,original)],[[],[]])
        self.assertEqual(m.regional_label('Square outline'),['Square outline'])
        self.assertEqual(m.regional_label('geometric mark'),[])

    def test_region_detection_rejects_dense_or_ambiguous_inputs_and_keeps_full_frame(self):
        for colour in ('white','black','gray'):
            with self.subTest(colour=colour), Image.new('RGB',(240,120),colour) as im:
                raw=im.tobytes()
                self.assertEqual(m.separated_regions(raw,240,120),[])
                packet=m.make_packet('a'*64,[240,120],[240,120],hashlib.sha256(raw).hexdigest(),'')
                calls=[]
                def native(prompt,region,w,h):
                    self.assertEqual((region,w,h),(raw,240,120));calls.append(prompt)
                    return '{"observations":[]}'
                self.assertEqual(m.regional_reply(native,packet,raw),'{"observations":[]}')
                self.assertEqual(calls,[packet['prompt']])
                hallucinated=m.regional_reply(lambda *_:'{"observations":[{"candidates":["triangle"],"rect":[0,0,1000,1000]}]}',packet,raw)
                self.assertEqual(m.parse(hallucinated,[240,120]),[])
        with Image.new('RGB',(120,240),'white') as im:
            d=ImageDraw.Draw(im)
            d.rectangle((20,20,80,65),outline='black',width=6)
            d.ellipse((20,150,80,195),outline='black',width=6)
            regions=m.separated_regions(im.tobytes(),120,240)
            self.assertEqual(len(regions),2)
            self.assertLess(regions[0][3],regions[1][1])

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
    def test_full_frame_generic_placeholders_are_not_sign_identifications(self):
        raw=json.dumps({'observations':[
            {'candidates':['glyph','unknown','triangle'],'rect':[10,10,200,200]},
            {'candidates':['Symbol.'],'rect':[300,300,500,500]}]})
        self.assertEqual(m.parse(raw,[100,100]),[
            {'candidates':['triangle'],'box':[1,1,19,19]},
            {'candidates':[],'box':[30,30,20,20]}])
        packet=m.make_packet('a'*64,[100,100],[100,100],'b'*64,'')
        self.assertIn('"candidates":[]',packet['prompt'])
        self.assertNotIn('glyph or short sign label',packet['prompt'])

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
class DenseInscriptionTests(unittest.TestCase):
    def test_fallback_original_pixels_and_uncertainty(self):
        w,h=201,183
        with Image.new('RGB',(w,h),(130,90,60)) as im:
            d=ImageDraw.Draw(im)
            for i in range(0,w,15): d.line((i,0,min(i+15,w-1),h-1),fill=(50,30,20),width=3)
            rgb=im.tobytes()
        packet={'prompt':'Full image','original':[402,366],'size':[w,h],'hint':'cuneiform'}
        answers=iter(['WEDGE','UNREADABLE','42','𒀀','AN','some phrase','unknown','DINGIR','TABLET'])
        count=[]
        def native(p,region,cw,ch):
            if len(count)<2:
                self.assertEqual((cw,ch,region),(w,h,rgb))
                count.append(p);return 'bad JSON'
            index=len(count)-2;row,col=divmod(index,3)
            x,r=col*w//3,(col+1)*w//3;y,b=row*h//3,(row+1)*h//3
            self.assertEqual((cw,ch),(r-x,b-y))
            self.assertEqual(region,b''.join(rgb[(j*w+x)*3:(j*w+r)*3] for j in range(y,b)))
            count.append(p);return next(answers)
        result=m.parse(m.regional_reply(native,packet,rgb),packet['original'])
        self.assertEqual(len(result),9);self.assertEqual(len(count),11)
        self.assertEqual([r['candidates'] for r in result],[[],[],[],['𒀀'],['AN'],[],[],['DINGIR'],[]])
        for r in result:
            x,y,w,h=r['box'];self.assertTrue(x>=0 and y>=0 and x+w<=402 and y+h<=366)
    def test_valid_empty_dense_full_frame_retries_original_crops(self):
        w,h=201,183
        with Image.new('RGB',(w,h),(130,90,60)) as im:
            d=ImageDraw.Draw(im)
            for i in range(0,w,15):d.line((i,0,min(i+15,w-1),h-1),fill=(50,30,20),width=3)
            rgb=im.tobytes()
        packet={'prompt':'full','original':[w,h],'size':[w,h],'hint':'cuneiform'}
        calls=[]
        def native(prompt,region,cw,ch):
            calls.append((prompt,region,cw,ch))
            if len(calls)==1:
                self.assertEqual(region,rgb)
                return '{"observations":[]}'
            return 'AN' if len(calls)==5 else 'unknown'
        result=m.parse(m.regional_reply(native,packet,rgb),packet['original'])
        self.assertEqual(len(calls),10)
        self.assertEqual(sum(bool(row['candidates']) for row in result),1)
        self.assertEqual(result[3]['candidates'],['AN'])
        for n,(_,region,cw,ch) in enumerate(calls[1:]):
            row,col=divmod(n,3)
            x,r=col*w//3,(col+1)*w//3;y,b=row*h//3,(row+1)*h//3
            self.assertEqual((cw,ch),(r-x,b-y))
            self.assertEqual(region,b''.join(rgb[(j*w+x)*3:(j*w+r)*3] for j in range(y,b)))
        def unresolved(prompt,*args):
            return '{"observations":[]}' if prompt=='full' else 'unknown'
        self.assertEqual(m.regional_reply(unresolved,packet,rgb),'{"observations":[]}')
    def test_blank_does_not_invent(self):
        rgb=bytes([120,80,70])*(90*90);packet={'prompt':'full','original':[90,90],'size':[90,90],'hint':'cuneiform'}
        calls=[]
        self.assertEqual(m.regional_reply(lambda *a:(calls.append(a),'bad')[1],packet,rgb),'{"observations":[]}')
        self.assertEqual(len(calls),2)
    def test_valid_full_frame_no_fallback(self):
        rgb=bytes([150,100,75,100,75,50])*(90*45);packet={'prompt':'full','original':[90,90],'size':[90,90],'hint':'cuneiform'}
        calls=[]
        result=m.regional_reply(lambda *a:(calls.append(a),'{"observations":[{"candidates":["𒀀"],"rect":[0,0,500,500]}]}')[1],packet,rgb)
        self.assertEqual(m.parse(result,[90,90])[0]['candidates'],['𒀀']);self.assertEqual(len(calls),1)

if __name__=='__main__':unittest.main()


