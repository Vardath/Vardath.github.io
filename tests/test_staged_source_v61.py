import unittest
from deepthort_local.staged_source import stage_existing,source_ranges,validate_source,StageError,sha,stage_new_python,working_context

class Council:
    def __init__(self,answers):self.answers=iter(answers);self.prompts=[]
    def _run(self,client,**kw):
        self.prompts.append(kw['prompt'])
        return next(self.answers)

class Model:
    def __init__(self,answers):self.answers=iter(answers);self.prompts=[]
    def chat(self,session,prompt,max_tokens):
        self.prompts.append(prompt)
        return next(self.answers)

class StagedSourceTests(unittest.TestCase):
    def test_preserves_exact_unselected_ranges(self):
        source='sectors = 100\r\n'+'# unchanged\r\n'*112
        spans=source_ranges(source)
        self.assertGreater(len(spans),1)
        model=Model([spans[0][2].replace('100','200')])
        council=Council(['EDIT\nIncrease sector count']+['KEEP']*(len(spans)-1))
        reviewed=[]
        result=stage_existing(model,council,model,session='build',path='map.py',
            goal='Increase sectors to 200',scope='Space game with mining and 200 sectors.',
            master_sha=sha('master'),source=source,review=lambda p,k:reviewed.append((p,k)))
        self.assertEqual(result['source'],source.replace('100','200'))
        self.assertEqual(result['before_sha256'],sha(source))
        self.assertEqual(result['changed_ranges'],1)
        self.assertEqual([kind for _,kind in reviewed],['plan','code'])
        self.assertIn('200',reviewed[-1][0])

    def test_named_function_edit_preserves_neighbouring_bytes(self):
        prefix='label = "a\\u2028b"\r\n\r\ndef unrelated():\r\n    return 1\r\n\r\n'
        target='@staticmethod\r\ndef target():\r\n    return 2\r\n'
        suffix='\r\ndef another():\r\n    return 3\r\n'
        source=prefix+target+suffix
        model=Model([target.replace('return 2','return 200')])
        council=Council(['EDIT\nChange only target return value'])
        result=stage_existing(model,council,model,session='exact',path='module.py',
            goal='Update function target',scope='Change target to return 200.',
            master_sha=sha('master'),source=source,review=lambda p,k:None)
        self.assertEqual(result['source'],prefix+target.replace('return 2','return 200')+suffix)
        self.assertEqual(len(council.prompts),1)
        self.assertEqual(council.prompts[0].split('EDITABLE RANGE ONLY:\n',1)[1],target)
        edited=[r for r in result['range_receipts'] if r['action']]
        self.assertEqual([(r['start'],r['end']) for r in edited],[(len(prefix),len(prefix)+len(target))])

    def test_large_named_function_across_many_packets(self):
        prefix='before = "preserve me"\r\n\r\n'
        target='def target():\r\n'+('    # '+('unchanged content '*6)+'\r\n')*180+'    return 2\r\n'
        suffix='\r\nafter = "preserve me too"\r\n'
        source=prefix+target+suffix
        spans=source_ranges(source,boundaries=[len(prefix),len(prefix)+len(target)])
        editable=[old for start,end,old in spans if len(prefix)<=start and end<=len(prefix)+len(target)]
        self.assertGreater(len(editable),8)
        decisions=['EDIT\nChange target return value' if 'return 2' in old else 'KEEP' for old in editable]
        model=Model([old.replace('return 2','return 200') for old in editable if 'return 2' in old])
        council=Council(decisions)
        result=stage_existing(model,council,model,session='large-exact',path='module.py',
            goal='Update function target',scope='Only target returns 200.',
            master_sha=sha('master'),source=source,review=lambda p,k:None)
        self.assertEqual(result['source'],prefix+target.replace('return 2','return 200')+suffix)
        self.assertEqual(len(council.prompts),len(editable))
        self.assertEqual([p.split('EDITABLE RANGE ONLY:\n',1)[1] for p in council.prompts],editable)
        self.assertEqual(result['changed_ranges'],1)

    def test_rejected_change_retries_without_accepting_bad_source(self):
        model=Model(['sectors = 50','sectors = 200'])
        council=Council(['EDIT\nSet 200 sectors'])
        def review(proposal,kind):
            if kind=='code' and '+sectors = 50' in proposal:raise ValueError('Wrong count')
        result=stage_existing(model,council,model,session='build',path='map.py',
            goal='Increase sectors to 200',scope='Space game.',master_sha=sha('master'),
            source='sectors = 100\n',review=review)
        self.assertEqual(result['source'],'sectors = 200\n')
        self.assertIn('Wrong count',model.prompts[1])

    def test_noop_and_invalid_syntax_do_not_complete(self):
        for decision,answers in [('KEEP',[]),('EDIT\nFix count',['sectors = ('])]:
            model=Model(answers*3)
            with self.assertRaises(StageError):
                stage_existing(model,Council([decision]),model,session='build',path='map.py',
                    goal='Change count',scope='Space game.',master_sha=sha('master'),
                    source='sectors = 100\n',review=lambda p,k:None)

    def test_fragment_recovers_after_more_than_two_rejections(self):
        from deepthort_local.staged_source import generate_fragment
        from deepthort_local.context_compaction import MAX_REQUEST_OUTPUT_TOKENS
        class Attempts:
            def __init__(self):
                self.answers=iter(['bad one','bad two','bad three','valid final'])
                self.budgets=[]
            def chat(self,session,prompt,max_tokens):
                self.budgets.append(max_tokens)
                return next(self.answers)
        model=Attempts()
        def validate(candidate):
            if candidate!='valid final\n':
                raise ValueError('Different concrete defect: '+candidate)
            return 'verified'
        result=generate_fragment(model,session='retry',request='Implement exact unit',
            old='\n',validate=validate)
        self.assertEqual(result,('valid final\n','verified'))
        self.assertEqual(model.budgets,[MAX_REQUEST_OUTPUT_TOKENS]*4)

    def test_large_fragment_and_repeat_rejection(self):
        from deepthort_local.staged_source import generate_fragment
        text='value = '+repr('x'*4500)
        fragment,_=generate_fragment(Model([text]),session='large',
            request='Implement exact unit',old='\n',
            validate=lambda candidate:validate_source('large.py',candidate))
        self.assertEqual(fragment,text+'\n')
        def reject(candidate):raise ValueError('Concrete persistent defect')
        with self.assertRaisesRegex(StageError,'stalled'):
            generate_fragment(Model(['same invalid','same invalid']),session='stalled',
                request='Implement unit',old='\n',validate=reject)

    def test_long_line_reconstructs_and_invalid_xml_is_refused(self):
        long_line='x'*1401
        self.assertEqual(''.join(span[2] for span in source_ranges(long_line)),long_line)

    def test_large_ordered_python_assembly_and_context_selection(self):
        import json
        units=[f'Define function component_{i} and its required implementation' for i in range(40)]
        fragments=[f'def component_{i}():\n    return {i}' for i in range(40)]
        model=Model(fragments)
        result=stage_new_python(model,Council([json.dumps({'units':units})]),model,
            session='large',path='components.py',goal='Implement all forty components',
            scope='Exact ordered component requirements.',master_sha=sha('master'),
            review=lambda p,k:None)
        self.assertEqual(result['changed_ranges'],40)
        self.assertEqual(result['source'], '\n\n'.join(fragments)+'\n')
        self.assertEqual(len(model.prompts),40)
        self.assertIn('omitted',model.prompts[-1])
        self.assertTrue(validate_source('components.py',result['source']))

    def test_paged_plan_rejects_repeated_goal_and_resumes(self):
        import json
        goals=[f'Define component {i}' for i in range(12)]
        pages=[{'units':goals[:4],'more':True},
               {'units':[goals[0]],'more':True},
               {'units':goals[4:8],'more':True},
               {'units':goals[8:],'more':False}]
        council=Council([json.dumps(page) for page in pages])
        model=Model([f'def component_{i}():\n    return {i}' for i in range(12)])
        reviewed=[]
        result=stage_new_python(model,council,model,session='paged',path='components.py',
            goal='Implement all twelve components',scope='Exact ordered component requirements.',
            master_sha=sha('master'),review=lambda p,k:reviewed.append((p,k)))
        self.assertEqual(result['changed_ranges'],12)
        self.assertEqual(sum(k=='plan' for _,k in reviewed),3)
        self.assertIn('Accepted ordered prefix: 4 units',council.prompts[1])
        self.assertIn('repeats an accepted goal',council.prompts[2])
        self.assertIn('Accepted ordered prefix: 8 units',council.prompts[3])

    def test_paged_plan_stagnation_blocks_before_generation(self):
        import json
        page=json.dumps({'units':['Define first component'],'more':True})
        model=Model([])
        with self.assertRaisesRegex(StageError,'stalled'):
            stage_new_python(model,Council([page,page,page]),model,session='stalled',
                path='components.py',goal='Implement components',scope='Exact requirements.',
                master_sha=sha('master'),review=lambda p,k:None)
        self.assertEqual(model.prompts,[])

    def test_dependency_lookup_recovers_omitted_interface(self):
        import json
        from deepthort_local.staged_source import generate_fragment,dependency_packet
        records=['def early_required(value: int):']+['def other_'+str(i)+'(): ' for i in range(100)]
        model=Model(['DEPENDENCY {"query":"early_required","page":0}',
                     'def later():\n    return early_required(1)'])
        candidate,_=generate_fragment(model,session='dependencies',request='Implement later function',
            old='\n',validate=lambda text:validate_source('later.py',text),observations=records)
        self.assertIn('return early_required(1)',candidate)
        self.assertIn('def early_required(value: int):',model.prompts[1])
        self.assertIn('EXACT DEPENDENCY EVIDENCE',model.prompts[1])
        _,packet=dependency_packet(records,'{"query":"not_observed","page":0}')
        self.assertEqual(json.loads(packet)['matches'],0)
        self.assertEqual(json.loads(packet)['exact_record_text'],'')

    def test_dependency_pages_reconstruct_exact_evidence(self):
        import json
        from deepthort_local.staged_source import dependency_packet
        records=['def dependency_'+str(i)+'(): '+('x'*400) for i in range(9)]
        _,first=dependency_packet(records,'{"query":"dependency_","page":0}')
        first=json.loads(first)
        pages=[first]
        for index in range(1,first['pages']):
            _,packet=dependency_packet(records,json.dumps({'query':'dependency_','page':index}))
            pages.append(json.loads(packet))
        text=''.join(page['exact_record_text'] for page in pages)
        self.assertEqual([json.loads(line)['record'] for line in text.splitlines()],records)
        self.assertTrue(all(page['evidence_sha']==sha(text) for page in pages))

    def test_working_context_keeps_exact_relevant_interface(self):
        import json
        units=['Define component '+str(i) for i in range(100)]+['Use critical_interface']
        observations=['def unrelated_'+str(i)+'(): '+('x'*80) for i in range(100)]
        observations.insert(0,'def critical_interface(value: int):')
        packet=json.loads(working_context(units,100,observations,budget=600))
        self.assertIn(observations[0],packet['observed'])
        self.assertGreater(packet['omitted']['observed'],0)
        self.assertEqual(len(packet['observed'])+packet['omitted']['observed'],len(observations))
        self.assertEqual(len(packet['completed'])+packet['omitted']['completed'],100)

    def test_invalid_xml(self):
        with self.assertRaises(StageError):validate_source('ship.xml','<ship>')
        self.assertTrue(validate_source('ship.xml','<ship/>'))

if __name__=='__main__':unittest.main()
