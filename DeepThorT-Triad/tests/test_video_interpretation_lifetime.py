import json,tempfile,time,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from deepthort_local import video_interpretation as v
from deepthort_local import typed_project_tool as guard
from deepthort_local.action_guards import snapshot_file
from deepthort_local.unattended_work import ActivityWatch

class VideoInterpretationLifetimeTests(unittest.TestCase):
    def test_admitted_review_survives_expiry_and_source_revalidation(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve()
            src=root/'clip.mp4';src.write_bytes(b'fixture')
            (root/'spec.json').write_text(json.dumps({'video':'clip.mp4','frames':[0]}))
            plan,_=guard.review(root,'spec.json','out.json',[],schema=v.SCHEMA,checked=v.checked,output_suffix='.json',extra=v.EXTRA)
            tools=[snapshot_file(src)]*4
            plan['guards'].extend(tools)
            clock=Mock(wraps=time)
            clock.time.return_value=plan['expires_at']+1
            with patch.object(v,'runtime',return_value=tools),patch.object(v,'time',clock),patch.object(guard,'require_storage'):
                with self.assertRaises(ValueError):v.execute(root,plan)
                clock.time.return_value=plan['expires_at']-1
                def finish(*args,**kwargs):
                    clock.time.return_value=plan['expires_at']+7200
                    return {'observations':[{'caption':'fixture'}]}
                with patch.object(v,'operation',side_effect=finish):
                    # Shared guard uses its actual clock at fresh entry, but
                    # subsequent execution revalidation uses admitted_at.
                    v.execute(root,plan)
                self.assertTrue((root/'out.json').is_file())
                (root/'out.json').unlink()
                clock.time.return_value=plan['expires_at']-1
                def changed(*args,**kwargs):
                    result=finish();src.write_bytes(b'changed');return result
                with patch.object(v,'operation',side_effect=changed):
                    with self.assertRaises(ValueError):v.execute(root,plan)
                self.assertFalse((root/'out.json').exists())

    def test_native_caption_wait_renews_on_activity(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();image=root/'frame.png';image.write_bytes(b'x')
            tools=[{'path':'node'},{'path':'script'}]
            now=[0]
            child=Mock(side_effect=[True]*5+[False]);child.code.return_value=0
            child.activity.side_effect=lambda:(now[0],0)
            def sleep(_):now[0]+=900
            def start(command,cwd,log,memory_limit):
                from contextlib import nullcontext
                log.write_text('IMAGE_CAPTION_JSON: '+json.dumps({'image':str(image),'caption':'fixture'})+'\n',encoding='utf-8')
                return nullcontext((1,child))
            with patch.object(v.sys,'platform','win32'),patch.object(v,'verify_guards'),patch.object(v,'require_storage'),patch.object(v.time,'sleep',sleep),patch('deepthort_local.triad_job.child_server',side_effect=start),patch('deepthort_local.unattended_work.ActivityWatch',side_effect=lambda alive:ActivityWatch(alive,clock=lambda:now[0])):
                self.assertEqual(v.captions([image],tools),['fixture'])
            self.assertGreater(now[0],900)
