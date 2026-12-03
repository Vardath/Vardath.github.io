import tempfile
import unittest
from pathlib import Path
from deepthort_local.unattended_work import ActivityWatch,INFERENCE_SECONDS,QUEUE_SECONDS,CLIENT_SECONDS
from deepthort_local.video_planning import requested_seconds,outline,save_plan,load_plan,binding
from deepthort_local.video_render import file_hash,stamp
from deepthort_local.visual_probe import scenario

class LongWorkTests(unittest.TestCase):
    def test_watchdog_renews_on_activity_not_wall_time(self):
        class Child:
            def activity(self):return (counter[0],0,0)
        counter=[0];clock=[0]
        watch=ActivityWatch(Child(),idle=30,clock=lambda:clock[0],interval=0)
        for minute in range(100):
            clock[0]+=60;counter[0]+=1
            watch.check('render')
        clock[0]+=31
        with self.assertRaisesRegex(TimeoutError,'no observed'):watch.check('render')

    def test_lease_order(self):
        self.assertGreater(CLIENT_SECONDS,INFERENCE_SECONDS+2*QUEUE_SECONDS)

    def test_ten_hour_plan_and_large_manifest_roundtrip(self):
        request,plan=scenario()
        request['prompt']='/video Produce a 10-hour narrated documentary'
        self.assertEqual(requested_seconds(request['prompt']),36000)
        self.assertEqual(requested_seconds('Create a ten hour video'),36000)
        plan['binding']=binding(request)
        plan['outline']['target_seconds']=36000
        row=plan['scripts'][0]
        plan['outline']['scenes']=[{'title':str(i),'intent':'Continue documentary'} for i in range(800)]
        plan['scripts']=[{**row,'scene':i+1,'narration':'A continuing narrated section. '*20} for i in range(800)]
        outline(plan['outline'])
        with tempfile.TemporaryDirectory() as tmp:
            path=save_plan(tmp,request,plan)
            self.assertGreater(path.stat().st_size,65536)
            self.assertEqual(load_plan(path,request),plan)
        self.assertEqual(stamp(36000000),'10:00:00,000')

    def test_streamed_media_hash_not_small_file_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'clip.mp4';path.write_bytes(b'fixture')
            with self.assertRaises(ValueError):file_hash(path,1)
            self.assertEqual(file_hash(path,None),file_hash(path))

if __name__=='__main__':unittest.main()
