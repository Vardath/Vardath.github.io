import unittest
from deepthort_local.visual_probe import exercise
from deepthort_local.stock_images import checked_url,NoRedirect
class VisualTests(unittest.TestCase):
    def test_asset_pipeline(self):
        self.assertEqual(exercise()['status'],'passed')
    def test_no_redirect_or_arbitrary_url(self):
        for url in ('http://upload.wikimedia.org/wikipedia/commons/x.png','https://upload.wikimedia.org.evil.test/wikipedia/commons/x.png','https://upload.wikimedia.org:443/wikipedia/commons/x.png','https://upload.wikimedia.org/private'):
            with self.assertRaises(ValueError):checked_url(url,'upload.wikimedia.org')
        with self.assertRaises(ValueError):NoRedirect().redirect_request(None,None,302,'',{},'https://evil.test')


    def test_interrupted_visual_resume_and_exclusive_manifest_publication(self):
        import tempfile
        from pathlib import Path
        from deepthort_local.visual_probe import scenario,fixture_png
        from deepthort_local.video_visuals import assign,status,inspect
        from deepthort_local.intelligence_mode_readiness import _file_guard
        request,plan=scenario();data=fixture_png();calls=[]
        def generator(description,cancelled=None):
            calls.append(description)
            return data,{'engine':'fixture','rights_status':'fixture only','illustration':True}
        def normalize(raw,dest,cancelled=None):
            dest.write_bytes(raw);return inspect(dest)
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            initial,root=status(folder,request,plan)
            self.assertEqual(initial['missing'],[1,2,3])
            self.assertFalse(root.exists())
            first=assign(folder,request,plan,1,'generate',generator=generator,normalizer=normalize)
            image=root/'scene-01'/'image.png';original=image.read_bytes()
            def interrupted(raw,dest,cancelled=None):
                dest.write_bytes(raw);raise RuntimeError('Simulated interrupted normalization')
            with self.assertRaisesRegex(RuntimeError,'interrupted'):
                assign(folder,request,plan,2,'generate',generator=generator,normalizer=interrupted)
            self.assertFalse((root/'scene-02').exists())
            stale=root/'.visual-abcdefgh';stale.mkdir();(stale/'partial.png').write_bytes(b'partial')
            temp=root/'.visual-manifest-abcdefgh';temp.write_text('partial')
            unrelated=root/'.visual-user-notes';unrelated.mkdir();(unrelated/'keep.txt').write_text('retain')
            with _file_guard(root/'.visual-owner.lock'):
                with self.assertRaises(RuntimeError):
                    assign(folder,request,plan,2,'generate',generator=generator,normalizer=normalize)
                with self.assertRaises(RuntimeError):status(folder,request,plan)
                self.assertTrue(stale.exists());self.assertTrue(temp.exists())
            partial,_=status(folder,request,plan)
            self.assertEqual(partial['missing'],[2,3])
            self.assertFalse(stale.exists());self.assertFalse(temp.exists())
            self.assertTrue((unrelated/'keep.txt').exists())
            before=len(calls)
            self.assertEqual(assign(folder,request,plan,1,'generate',generator=generator,normalizer=normalize),first)
            for n in partial['missing']:
                assign(folder,request,plan,n,'generate',generator=generator,normalizer=normalize)
            final,_=status(folder,request,plan)
            self.assertEqual(final['missing'],[])
            self.assertEqual(len(calls)-before,2)
            self.assertEqual(image.read_bytes(),original)
            self.assertEqual(final['scenes'][0],first)
            image.write_bytes(b'damaged')
            with self.assertRaises(ValueError):status(folder,request,plan)
