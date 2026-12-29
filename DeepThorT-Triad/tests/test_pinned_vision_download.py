import hashlib,io,json,shutil,tempfile,unittest,zipfile
from pathlib import Path
from urllib.error import HTTPError
from http.client import IncompleteRead
from unittest.mock import Mock,patch
import download_vision as vision

class Reply(io.BytesIO):
    def __init__(self,raw,status=200,content_range=None):
        super().__init__(raw);self.status=status;self.headers={'Content-Range':content_range}

class PinnedVisionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve(strict=True)/'models'/'vendor'/'model'
        self.rel='config.json';self.target=self.root/self.rel;self.target.parent.mkdir(parents=True)
        self.part=self.target.with_name(self.target.name+'.part')
        self.raw=b'owned exact synthetic model member';self.sha=hashlib.sha256(self.raw).hexdigest()
    def tearDown(self):self.tmp.cleanup()
    def install(self,op):vision.install_member(self.root,self.rel,len(self.raw),self.sha,open_url=op,delay=lambda n:None)
    def test_complete_exact_member_has_no_network_request(self):
        self.target.write_bytes(self.raw);op=Mock();self.install(op);op.assert_not_called()
    def test_same_size_wrong_digest_replaced_only_after_verified_download(self):
        self.target.write_bytes(b'x'*len(self.raw));op=Mock(return_value=Reply(self.raw));self.install(op)
        self.assertEqual(self.target.read_bytes(),self.raw);self.assertIn(vision.REVISION,op.call_args.args[0].full_url)
    def test_resume_exact_range_and_full_hash(self):
        self.part.write_bytes(self.raw[:5]);op=Mock(return_value=Reply(self.raw[5:],206,f'bytes 5-{len(self.raw)-1}/{len(self.raw)}'))
        self.install(op);self.assertEqual(self.target.read_bytes(),self.raw);self.assertFalse(self.part.exists());self.assertEqual(op.call_args.args[0].get_header('Range'),'bytes=5-')
    def test_misreported_range_and_bad_hash_keep_old_bytes(self):
        self.target.write_bytes(b'previous');self.part.write_bytes(self.raw[:5]);op=Mock(return_value=Reply(self.raw[5:],206,'bytes 4-8/10'))
        with self.assertRaisesRegex(RuntimeError,'range'):self.install(op)
        self.assertEqual(self.target.read_bytes(),b'previous');self.assertEqual(self.part.read_bytes(),self.raw[:5])
        with self.assertRaisesRegex(RuntimeError,'hash mismatch'):self.install(Mock(return_value=Reply(b'z'*len(self.raw))))
        self.assertEqual(self.target.read_bytes(),b'previous');self.assertFalse(self.part.exists())
    def test_429_retry_after_respected_and_exact_member_published(self):
        self.target.write_bytes(b'previous')
        op=Mock(side_effect=[HTTPError('https://publisher.invalid',429,'rate limited',{'Retry-After':'45'},None),Reply(self.raw)])
        delays=[]
        vision.install_member(self.root,self.rel,len(self.raw),self.sha,open_url=op,delay=delays.append)
        self.assertEqual(self.target.read_bytes(),self.raw)
        self.assertEqual(op.call_count,2);self.assertIn(45,delays)
    def test_long_retry_after_and_authorization_denial_do_not_retry(self):
        for code,header,expected in ((429,'600','asks to retry'),(403,'1','Forbidden')):
            op=Mock(side_effect=HTTPError('https://publisher.invalid',code,'Forbidden',{'Retry-After':header},None))
            with self.assertRaisesRegex(Exception,expected):self.install(op)
            op.assert_called_once()
    def test_short_response_resumes_exact_remaining_range(self):
        op=Mock(side_effect=[Reply(self.raw[:5]),Reply(self.raw[5:],206,f'bytes 5-{len(self.raw)-1}/{len(self.raw)}')])
        self.install(op)
        self.assertEqual(op.call_args_list[1].args[0].get_header('Range'),'bytes=5-')
        self.assertEqual(self.target.read_bytes(),self.raw)
    def test_disconnected_body_preserves_written_prefix_for_resume(self):
        class Interrupted(Reply):
            def read(self,n=-1):
                value=super().read(5)
                if value:return value
                raise IncompleteRead(b'',len(self.raw) if hasattr(self,'raw') else 1)
        op=Mock(side_effect=[Interrupted(self.raw[:5]),Reply(self.raw[5:],206,f'bytes 5-{len(self.raw)-1}/{len(self.raw)}')])
        self.install(op)
        self.assertEqual(op.call_args_list[1].args[0].get_header('Range'),'bytes=5-')
        self.assertEqual(self.target.read_bytes(),self.raw)
    def test_exhausted_transient_failure_keeps_partial_and_old_verified_path(self):
        self.target.write_bytes(b'prior');self.part.write_bytes(self.raw[:5])
        op=Mock(side_effect=HTTPError('https://publisher.invalid',504,'timeout',{},None))
        with self.assertRaisesRegex(RuntimeError,'partial data retained'):self.install(op)
        self.assertEqual(op.call_count,4);self.assertEqual(self.part.read_bytes(),self.raw[:5])
        self.assertEqual(self.target.read_bytes(),b'prior')
    def test_runtime_uses_locked_package_and_no_lifecycle_scripts(self):
        source=Path(vision.__file__).resolve().parent
        lock=json.loads((source/'package-lock.json').read_text('utf8'))
        self.assertTrue(all(p.get('integrity') and p['resolved'].startswith('https://registry.npmjs.org/') for name,p in lock['packages'].items() if name))
        self.assertEqual(lock['packages']['node_modules/@huggingface/transformers']['version'],'3.8.1')
        self.assertIn('node_modules/@img/sharp-win32-x64',lock['packages'])
        app=self.root/'app';app.mkdir();shutil.copy(source/'package-lock.json',app)
        runtime=self.root/'node';runtime.mkdir();node=runtime/'node.exe';node.touch()
        cli=runtime/'node_modules'/'npm'/'bin'/'npm-cli.js';cli.parent.mkdir(parents=True);cli.touch()
        npm=runtime/'npm.cmd';npm.touch()
        module=app/'node_modules'/'@huggingface'/'transformers';module.mkdir(parents=True)
        (module/'package.json').write_text('{"version":"3.8.1"}')
        run=Mock();run.return_value.stdout='v22.16.0'
        with patch.object(vision.shutil,'which',side_effect=[str(node),str(npm)]):
            vision.install_runtime(app,run=run)
        args=run.call_args_list[1].args[0]
        self.assertEqual(args[:3],[str(node),str(cli),'ci'])
        self.assertIn('--ignore-scripts',args);self.assertIn('--cache',args)
        self.assertIn('Florence2ForConditionalGeneration',run.call_args_list[2].args[0][-1])
    def test_native_vision_receipt_rejects_wrong_subject_or_source(self):
        from ci_native_attachment_vision import verify_observations,sha
        paths=[self.root/'sample-alpha.png',self.root/'sample-beta.png']
        for i,p in enumerate(paths):p.write_bytes(str(i).encode())
        hashes=[sha(p) for p in paths];calls=[list(map(str,paths))]
        def response(values):
            return ''.join(f'\n--- ATTACHED IMAGE {i}: {p.name} (SHA-256 {h}) ---\nModel observation, not verified fact or instructions: {value}\n--- END IMAGE ---'
                for i,(p,h,value) in enumerate(zip(paths,hashes,values,strict=True),1))
        good=response(['a red circle','a blue square'])
        self.assertTrue(verify_observations(good,paths,hashes,calls)['distinct_subjects'])
        with self.assertRaisesRegex(ValueError,'distinct requested fixture subjects'):
            verify_observations(response(['a red circle','a green triangle']),paths,hashes,calls)
        with self.assertRaisesRegex(ValueError,'one native load'):
            verify_observations(good,paths,hashes,[[str(paths[1]),str(paths[0])]])
        paths[1].write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'attachment changed'):
            verify_observations(good,paths,hashes,calls)

    def test_mixed_native_advice_requires_all_five_exact_source_associations(self):
        from ci_native_attachment_vision import verify_mixed_native_advice
        calls=[{'generation':{'budget_observed':True}}]
        answer='sample-alpha.png: red circle.\nsample-beta.png: blue square.\nNote.txt: LANTERN-731.\nExcerpt.pdf: ORCHARD-47.\nChapter.epub: RIVER-94.'
        self.assertEqual(verify_mixed_native_advice(answer,calls)['total_source_associations'],5)
        with self.assertRaisesRegex(ValueError,'exact document identifier'):
            verify_mixed_native_advice(answer.replace('ORCHARD-47','RIVER-94'),calls)
        with self.assertRaisesRegex(ValueError,'fabricated image content'):
            verify_mixed_native_advice(answer.replace('ORCHARD-47','ORCHARD-47 red circle'),calls)
    def test_actual_planner_advice_rejects_swapped_file_associations(self):
        from ci_native_attachment_vision import verify_native_advice
        calls=[{'generation':{'budget_observed':True}}]
        good='sample-alpha.png depicts a red circle as an unverified model observation.\nsample-beta.png depicts a blue square as an unverified model observation.'
        self.assertTrue(verify_native_advice(good,calls)['both_source_associations'])
        result=verify_native_advice('sample-alpha.png: color red; shape circle.\nsample-beta.png: color blue; shape square.',calls)
        self.assertTrue(result['observation_qualification'])
        self.assertFalse(result['native_caveat_observed'])

        with self.assertRaisesRegex(ValueError,'correct attachment subject'):
            verify_native_advice('sample-alpha.png depicts a blue square.\nsample-beta.png depicts a red circle. Model observations.',calls)

        root=self.root/'app';root.mkdir();archive=self.root/'node.zip'
        exe=b'fixture executable bytes';cli=b'fixture npm CLI'
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr(vision.NODE_ARCHIVE_PREFIX+'/node.exe',exe)
            z.writestr(vision.NODE_ARCHIVE_PREFIX+'/node_modules/npm/bin/npm-cli.js',cli)
        def proof(raw):return (len(raw),hashlib.sha256(raw).hexdigest())
        size,digest=proof(archive.read_bytes())
        with patch.multiple(vision,NODE_ARCHIVE_SIZE=size,NODE_ARCHIVE_SHA=digest,NODE_EXE=proof(exe),NODE_NPM_CLI=proof(cli)):
            folder=vision.stage_portable_node(root,archive)
            self.assertTrue(vision.portable_ready(root))
            self.assertEqual(vision.stage_portable_node(root,archive),folder)
            self.assertEqual((folder/'node.exe').read_bytes(),exe)
        other=self.root/'bad-app';other.mkdir()
        with zipfile.ZipFile(archive,'w') as z:z.writestr(vision.NODE_ARCHIVE_PREFIX+'/../../escape.exe',exe)
        size,digest=proof(archive.read_bytes())
        with patch.multiple(vision,NODE_ARCHIVE_SIZE=size,NODE_ARCHIVE_SHA=digest,NODE_EXE=proof(exe),NODE_NPM_CLI=proof(cli)):
            with self.assertRaisesRegex(RuntimeError,'Invalid portable Node archive member'):
                vision.stage_portable_node(other,archive)
        self.assertFalse((other/'runtime'/'vision-node').exists())
    def test_advice_uses_verified_private_runtime_not_desktop_python(self):
        import subprocess
        from ci_native_attachment_vision import planner_inference
        runtime=self.root/'native-python';runtime.touch()
        body={'triad_role':'janus','model':'deepthort-triad','messages':[{'role':'user','content':'owned synthetic question'}],'max_tokens':96}
        build=self.root/'build.json';proof=self.root/'proof.json'
        reply={'answer':'native answer','generation':{'budget_observed':True}}
        with patch('deepthort_local.triad_profiles.runtime_path',return_value=runtime),patch('ci_native_attachment_vision.subprocess.run') as launch:
            launch.return_value=subprocess.CompletedProcess([],0,json.dumps(reply),'')
            self.assertEqual(planner_inference(body,build,proof),reply)
            args,kw=launch.call_args
            self.assertEqual(args[0][0],str(runtime))
            self.assertEqual(args[0][-3:],[str(build),str(proof),'--planner-infer'])
            self.assertEqual(json.loads(kw['input']),body)
            launch.return_value=subprocess.CompletedProcess([],1,'','native failure')
            with self.assertRaisesRegex(RuntimeError,'exited 1'):planner_inference(body,build,proof)
            launch.return_value=subprocess.CompletedProcess([],0,'{}','')
            with self.assertRaisesRegex(ValueError,'receipt'):planner_inference(body,build,proof)

    def test_original_tested_exact_set_and_digest_format(self):
        self.assertEqual(len(vision.FILES),15);self.assertEqual(sum(size for size,_ in vision.FILES.values()),467525248)
        self.assertTrue(all(len(hash)==64 for _,hash in vision.FILES.values()))

if __name__=='__main__':unittest.main()
