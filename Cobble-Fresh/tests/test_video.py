import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from cobble.video import Scene, VideoRenderer, allocate_frames, checkpoint_slices

class Timeline(unittest.TestCase):
    def test_frame_timing_does_not_drift_across_long_video(self):
        many=tuple(Scene('frame.ppm',0.1) for _ in range(1000))
        self.assertEqual(sum(allocate_frames(many)),2400)
        ten_hours=(Scene('frame0.ppm',36000/2),Scene('frame1.ppm',36000/2))
        self.assertEqual(sum(allocate_frames(ten_hours)),24*36000)
        checkpoints=tuple(checkpoint_slices(24*36000))
        self.assertEqual(len(checkpoints),300)
        self.assertEqual(set(checkpoints),{24*120})
        self.assertEqual(sum(checkpoints),24*36000)

@unittest.skipUnless(Path('/usr/bin/ffmpeg').is_file() and Path('/usr/bin/ffprobe').is_file(),'video tools unavailable')
class Video(unittest.TestCase):
    def test_verified_real_video_and_independent_scene_resume(self):
        with TemporaryDirectory() as path:
            root=Path(path)
            for i,color in enumerate((b'\xff\x00\x00',b'\x00\x00\xff')):
                (root/f'frame{i}.ppm').write_bytes(b'P6\n8 8\n255\n'+color*64)
            renderer=VideoRenderer(root)
            scenes=(Scene('frame0.ppm',.5),Scene('frame1.ppm',.5))
            initial=renderer.render(scenes,'clip.mp4')
            self.assertEqual(initial['scene_count'],2)
            self.assertEqual(initial['cached_scenes'],0)
            self.assertAlmostEqual(initial['verified_seconds'],1,delta=.1)
            with self.assertRaisesRegex(ValueError,'frame count'):
                renderer._inspect(root/'clip.mp4',25/24)
            after=VideoRenderer(root).render(scenes,'clip-reopened.mp4')
            self.assertEqual(after['cached_scenes'],2)
            self.assertEqual(initial['sha256'],after['sha256'])
            with self.assertRaises(FileExistsError):
                renderer.render(scenes,'clip.mp4')
            target=root/'clip.mp4'
            mark=target.stat().st_mtime_ns
            self.assertEqual(renderer.render(scenes,'clip.mp4',recover_existing=True)['sha256'],initial['sha256'])
            self.assertEqual(target.stat().st_mtime_ns,mark)
            modified=target.read_bytes()+b'foreign edit'
            target.write_bytes(modified)
            with self.assertRaisesRegex(FileExistsError,'was not overwritten'):
                renderer.render(scenes,'clip.mp4',recover_existing=True)
            self.assertEqual(target.read_bytes(),modified)

    def test_real_soundtrack_and_silence_padding(self):
        import array
        import subprocess
        import wave
        with TemporaryDirectory() as path:
            root=Path(path)
            (root/'frame.ppm').write_bytes(b'P6\n8 8\n255\n'+b'\x00\xff\x00'*64)
            with wave.open(str(root/'tone.wav'),'wb') as f:
                f.setnchannels(1); f.setsampwidth(2); f.setframerate(8000)
                f.writeframes(array.array('h',([8500]*10+[-8500]*10)*320).tobytes())
            result=VideoRenderer(root).render((Scene('frame.ppm',1.25),),'mix.mp4',audio='tone.wav')
            self.assertTrue(result['has_audio'])
            self.assertAlmostEqual(result['verified_seconds'],1.25,delta=.1)
            samples=array.array('h')
            samples.frombytes(subprocess.check_output(['/usr/bin/ffmpeg','-hide_banner','-loglevel','error',
               '-i',root/'mix.mp4','-map','0:a:0','-ac','1','-ar','8000','-f','s16le','-']))
            self.assertGreater(max(abs(x) for x in samples[:5000]),2000)
            self.assertLess(max(abs(x) for x in samples[-1000:]),250)

    def test_can_recover_a_scene_commit_interrupted_before_receipt(self):
        with TemporaryDirectory() as path:
            root=Path(path)
            (root/'frame.ppm').write_bytes(b'P6\n8 8\n255\n'+b'\x00\x00\xff'*64)
            renderer=VideoRenderer(root)
            scene=Scene('frame.ppm',.5)
            video,_=renderer.render_scene(scene,12)
            receipt=video.with_suffix('.json')
            expected=json.loads(receipt.read_text())
            receipt.unlink() # crash boundary: complete immutable bytes, no database/receipt yet
            reloaded=VideoRenderer(root)
            reopened,resumed=reloaded.render_scene(scene,12)
            self.assertEqual(reopened,video)
            self.assertFalse(resumed)
            self.assertEqual(json.loads(receipt.read_text()),expected)
            self.assertTrue(reloaded.render_scene(scene,12)[1])

    def test_single_scene_reuses_its_shorter_render_checkpoints(self):
        with TemporaryDirectory() as path:
            root=Path(path)
            (root/'still.ppm').write_bytes(b'P6\n8 8\n255\n'+bytes([20,40,80])*64)
            scenes=(Scene('still.ppm',5.5),)
            status=[]
            options=dict(checkpoint_frames=48)
            first=VideoRenderer(root,**options).render(scenes,'clip.mp4',progress=status.append)
            second=VideoRenderer(root,**options).render(scenes,'again.mp4')
            self.assertEqual(first['scene_count'],1)
            self.assertEqual(first['checkpoint_clips'],3)
            self.assertEqual(second['cached_scenes'],3)
            self.assertEqual(first['sha256'],second['sha256'])
            self.assertIn('3/3 video checkpoints',status[-2])
