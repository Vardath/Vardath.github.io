import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from ci_native_distinct_memory import (CANDIDATE_BYTES,CANDIDATE_WEIGHT_BYTES,CANDIDATE_REVISION,
    CANDIDATE_REPO,candidate_manifest,diagnostic_profile,cases,validate_recall,candidate_path)
from deepthort_local.triad_profiles import REQUIRED,MEMORY_PROFILE
class DistinctMemoryProof(unittest.TestCase):
    def publisher(self):
        small=sorted(REQUIRED-{'openvino_model.bin'})
        rows=[{'rfilename':'openvino_model.bin','size':CANDIDATE_WEIGHT_BYTES,'lfs':{'sha256':'a'*64}}]
        for i,n in enumerate(small):
            size=(CANDIDATE_BYTES-CANDIDATE_WEIGHT_BYTES-len(small)+1 if i==0 else 1)
            rows.append({'rfilename':n,'size':size,'blobId':'b'*40})
        return {'sha':CANDIDATE_REVISION,'siblings':rows}
    def test_exact_publisher_manifest(self):
        source=self.publisher();manifest=candidate_manifest(source)
        self.assertEqual((manifest['repo'],manifest['revision']),(CANDIDATE_REPO,CANDIDATE_REVISION))
        self.assertEqual(sum(v['size'] for v in manifest['files'].values()),CANDIDATE_BYTES)
        for change in ('wrong_revision','wrong_size','duplicate','missing','bad_digest'):
            data=self.publisher()
            if change=='wrong_revision':data['sha']='c'*40
            elif change=='wrong_size':data['siblings'][0]['size']+=1
            elif change=='duplicate':data['siblings'].append(data['siblings'][0])
            elif change=='missing':data['siblings'].pop()
            else:data['siblings'][0]['lfs']['sha256']='wrong'
            with self.subTest(change=change),self.assertRaises(ValueError):candidate_manifest(data)
    def test_diagnostic_is_owned_hosted_windows_only(self):
        with TemporaryDirectory() as tmp,TemporaryDirectory() as other:
            root=Path(tmp)/'owned';root.mkdir()
            env={'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_TEMP':tmp}
            self.assertEqual(diagnostic_profile('memory',root,'active',env=env,platform='win32'),(None,MEMORY_PROFILE[2]))
            with patch('ci_native_distinct_memory.verified_candidate') as checked:
                self.assertEqual(diagnostic_profile('memory',root,'long_term',env=env,platform='win32'),
                                 (candidate_path(root),CANDIDATE_REVISION))
                checked.assert_called_once_with(candidate_path(root))
            for role,path,lane,e,p in [('sentinel',root,'long_term',env,'win32'),
               ('memory',root,'bogus',env,'win32'),('memory',other,'long_term',env,'win32'),
               ('memory',root,'long_term',dict(env,GITHUB_ACTIONS='false'),'win32'),
               ('memory',root,'long_term',env,'linux')]:
                with self.subTest(role=role,lane=lane,platform=p), self.assertRaises(ValueError):
                    diagnostic_profile(role,path,lane,env=e,platform=p)
    def test_exact_scoped_records_and_native_final_order(self):
        for lane in ('active','long_term'):
            self.assertEqual(len(cases(lane)),2)
            for session,prompt,packet,expected in cases(lane):
                events=[{'mode':'--rank-recall','data':packet,'result':{'order':expected}}]
                answer=json.dumps({'order':expected})
                self.assertTrue(validate_recall(expected,packet,events,answer))
                for bad in ([],[dict(events[0],mode='other')],[dict(events[0],data={})],
                            [dict(events[0],result={'order':[]})]):
                    with self.assertRaises(ValueError):validate_recall(expected,packet,bad,answer)
                with self.assertRaises(ValueError):validate_recall(expected,packet,events,'{"order":[]}')

    def test_diagnostic_orchestration_requires_both_lane_replies_and_caps(self):
        from contextlib import contextmanager
        import threading,time
        from ci_native_distinct_memory import feasibility
        from deepthort_local.triad_job import MEMORY_SPECIALIST_LIMIT
        from deepthort_local.role_library import RECALL_CHOICE
        from deepthort_local.triad_profiles import MODEL_ID
        cap=16*1024**3;group_limit=cap-1024**3
        for mode in ('ok','wrong_final','over_cap'):
            with self.subTest(mode=mode),TemporaryDirectory() as tmp:
                root=Path(tmp);proof=root/'proof.json';barrier=threading.Barrier(2)
                workers={lane:{'lane':lane,'pid':pid,'port':pid,'key':'fixture','alive':lambda:True}
                         for lane,pid in (('active',101),('long_term',202))}
                @contextmanager
                def group():yield object(),group_limit
                def start(stack,handle,lane,build,output):return workers[lane]
                def snapshot(rows):
                    peak=MEMORY_SPECIALIST_LIMIT+1 if mode=='over_cap' else 2*1024**3
                    return {'slots':2,'workers':{str(w['pid']):{'peak_commit_bytes':peak} for w in rows},
                            'sum_private_commit_bytes':2*1024**3}
                def native_request(port,path,key,body,timeout):
                    self.assertEqual((path,key,body['model']),('/v1/chat/completions','fixture','memory'))
                    prompt=body['messages'][-1]['content']
                    if prompt.startswith('Choose the next operation'):
                        barrier.wait(5);time.sleep(.02);answer=RECALL_CHOICE
                    else:
                        exact=prompt.split('Verified scoped ordering: ',1)[1]
                        # Pure fixture response; actual native model proof is a
                        # separate hosted stage and is not granted by this test.
                        answer='{"order":[]}' if mode=='wrong_final' and port==202 else exact
                    return {'model':'memory','choices':[{'message':{'content':answer},'finish_reason':'stop'}],
                            'generation':{'budget_observed':True}}
                def invoke(mode,packet,**kw):
                    self.assertEqual(mode,'--rank-recall')
                    relevant='A7' if packet['query']=='glossary' else 'L2'
                    ids=[r['id'] for r in packet['records']]
                    self.assertIn(relevant,ids)
                    return {'order':[relevant]+[i for i in ids if i!=relevant]}
                with (patch('ci_native_distinct_memory.start_worker',side_effect=start),
                      patch('deepthort_local.triad_job.model_group',group),
                      patch('deepthort_local.triad_job.verify_root_cap',return_value=(cap,cap,cap,4000)),
                      patch('deepthort_local.memory_instance_probe.sample',side_effect=snapshot),
                      patch('triad_server.request',side_effect=native_request),
                      patch('deepthort_local.triad_profiles.runtime_path',return_value=Path(__file__)),
                      patch('deepthort_local.intelligence_runtime.invoke',side_effect=invoke)):
                    record={'source_commit':'a'*40,'setup_sha256':'b'*64}
                    if mode=='ok':
                        feasibility(record,root/'build.json',proof)
                        value=json.loads(proof.read_text())
                        self.assertEqual(len(value['recalls']),4)
                        self.assertEqual(set(value['worker_pids'].values()),{101,202})
                        self.assertEqual(value['memory_worker_limit'],MEMORY_SPECIALIST_LIMIT)
                        self.assertGreater(value['native_request_overlap_seconds'],0)
                        self.assertFalse(value['production_broker_verified'])
                        self.assertFalse(value['whole_release_verified'])
                    else:
                        with self.assertRaises((ValueError,RuntimeError)):
                            feasibility(record,root/'build.json',proof)
                        self.assertFalse(proof.exists())
