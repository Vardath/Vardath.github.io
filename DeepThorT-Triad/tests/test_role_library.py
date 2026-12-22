import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from deepthort_local.client import LocalModelClient
from deepthort_local.role_library import MARKER,creative_turn,literal_math,offered,guidance,prepare_precedence_request,run_request,OPERATIONS,HOST_BOUND_OPERATIONS
from deepthort_local.intelligence_runtime import MODES

REQUEST=MARKER+'{"operation":"mathematical","input":{"coefficients":[[2,1],[1,-1]],"constants":[7,2]}}'
RESULT={'status':'unique','values':['3','1'],'verified_by_substitution':True}

class RoleLibraryTests(unittest.TestCase):
    def test_midi_bpm_is_not_an_unrequested_unit_conversion(self):
        generate=Mock(return_value='{"bpm":100}')
        creative_turn(generate,'Produce exact score','Compose a MIDI score at 100 BPM with exact pitch-duration ticks.')
        generate.assert_called_once_with('Produce exact score')
        generate.reset_mock()
        creative_turn(generate,'Produce exact score','Convert 100 BPM to seconds per beat for this MIDI score.')
        self.assertIn('unit-conversion',generate.call_args[0][0])

    def test_read_only_evidence_does_not_have_to_bypass_receptionist_role(self):
        from deepthort_local.agent_doctrine import role_instruction
        policy=role_instruction('receptionist')
        self.assertIn('Use offered read-only evidence tools directly',policy)
        self.assertIn('Do not launch project jobs',policy)
        packet=guidance(offered('These equations describe a bill. What are x and y as exact fractions?'))
        self.assertIn('mathematical (coefficients constants)',packet)
        self.assertIn(MARKER,packet)
        self.assertIn('No code fences',packet)
        self.assertIn('If no listed tool can verify the request, answer normally',packet)

    def test_coverage_of_dispatch_inventory(self):
        modes={'--'+x for x in OPERATIONS}
        self.assertEqual(modes|set(HOST_BOUND_OPERATIONS),MODES)
        self.assertFalse(modes&set(HOST_BOUND_OPERATIONS))

    def test_both_memory_lanes_and_all_text_roles_invoke_return_and_save(self):
        for role,session in [('janus','plan-fixture'),('sentinel','guard-fixture'),('implementation','build-fixture'),
                ('receptionist','interactive-fixture'),('memory','memory-fixture'),('memory','observer-fixture')]:
            with self.subTest(role=role,session=session),tempfile.TemporaryDirectory() as tmp:
                client=LocalModelClient(Path(tmp)/'s.sqlite'); calls=[]
                def reply(req,timeout):
                    packet=json.loads(req.data);calls.append(packet)
                    return io.BytesIO(json.dumps({'model':'deepthort-triad','triad_role':role,'choices':[
                        {'message':{'content':REQUEST if len(calls)==1 else '[3,1]'}}]}).encode())
                with patch('deepthort_local.triad_profiles.runtime_path',return_value=Path(__file__)),\
                     patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=reply)),\
                     patch('deepthort_local.intelligence_runtime.invoke',return_value=RESULT) as invoke:
                    self.assertEqual(client.chat_as(role,session,'Inspect these equations and keep the output shape.',256),'[3,1]')
                invoke.assert_called_once_with('--mathematical',{'coefficients':[[2,1],[1,-1]],'constants':[7,2]},timeout=8)
                self.assertEqual([c['triad_role'] for c in calls],[role,role])
                self.assertIn('"verified_by_substitution":true',calls[1]['messages'][-1]['content'])
                self.assertEqual(len(client.display_history(session)),2)
                if role=='memory':
                    self.assertEqual({c['memory_lane'] for c in calls},{'active' if session.startswith('memory') else 'long_term'})

    def test_gemma_receives_tool_result_on_same_generation_connection(self):
        generate=Mock(side_effect=[REQUEST,'{"notes":[60]}'])
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=RESULT) as invoke:
            self.assertEqual(creative_turn(generate,'Return score JSON','Check the tempo equations.'),'{"notes":[60]}')
        invoke.assert_called_once()
        self.assertIn('"values":["3","1"]',generate.call_args[0][0])

    def test_gemma_uses_explicit_equations_before_generation(self):
        generate=Mock(return_value='{"bpm":96}')
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=RESULT) as invoke:
            creative_turn(generate,'Return score JSON','Solve 2x+y=7 and x-y=2. Use the result as tempo evidence.')
        invoke.assert_called_once();generate.assert_called_once()
        self.assertIn('x = 3; y = 1',generate.call_args[0][0])

    def test_unknown_tools_privileged_input_and_invalid_json_do_not_dispatch(self):
        bad=[MARKER+'{"operation":"browser-form-replay","input":{}}',
             MARKER+'{"operation":"mathematical","input":{"coefficients":[["file:///foo"]],"constants":[1]}}',
             MARKER+'{"operation":"mathematical","operation":"rules","input":{}}',
             MARKER+'{"operation":"mathematical","input":{"coefficients":[],"constants":NaN}}',
             MARKER+'{"operation":"mathematical","input":{"coefficients":[],"constants":[],"path":"foo"}}']
        with patch('deepthort_local.intelligence_runtime.invoke') as invoke:
            for value in bad:self.assertTrue(run_request(value,('mathematical',)).startswith('No result'))
        invoke.assert_not_called()

    def test_windows_model_literal_equations_replay_uses_the_original_solver(self):
        try:
            import sympy
        except ImportError:
            self.skipTest('Original math library not installed in this lightweight test runtime')
        from deepthort_local.mathematical_reasoning import solve_linear
        captured=MARKER+'{"operation":"mathematical","input":{"equations":["3x - y = 7","2x + 5y = 8"]}}'
        prompt='Two equations describe a bill: 3x - y = 7, and 2x + 5y = 8. What are x and y as exact fractions?'
        with tempfile.TemporaryDirectory() as tmp:
            client=LocalModelClient(Path(tmp)/'s.sqlite')
            packets=[]
            def reply(req,timeout):
                packet=json.loads(req.data);packets.append(packet)
                if len(packets)==1:
                    self.assertIn('list of the two literal equation strings',packet['messages'][0]['content'])
                    answer=captured
                else:
                    self.assertIn('"named_solution":{"x":"43/17","y":"10/17"}',packet['messages'][-1]['content'])
                    answer='x = 43/17; y = 10/17.'
                return io.BytesIO(json.dumps({'model':'deepthort-triad','triad_role':'receptionist',
                    'choices':[{'message':{'content':answer}}]}).encode())
            def runtime(mode,data,**kw):
                self.assertEqual(mode,'--mathematical')
                return solve_linear(**data)
            with patch('deepthort_local.triad_profiles.runtime_path',return_value=Path(__file__)), \
                 patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=reply)), \
                 patch('deepthort_local.intelligence_runtime.invoke',side_effect=runtime) as invoke:
                self.assertEqual(client.chat_as('receptionist','windows-replay',prompt,280,library_request=prompt),
                                 'x = 43/17; y = 10/17.')
            self.assertEqual(len(packets),2)
            invoke.assert_called_once_with('--mathematical',{'coefficients':[[3,-1],[2,5]],'constants':[7,8]},timeout=8)

    def test_literal_equation_variant_preserves_the_argument_boundary(self):
        variants=[
            ['3x-y=7'],
            ['3x-y=7','2x+5y=8','x+y=0'],
            ['3x-y=7','2x+5y=8; echo example'],
            ['3x-y=7','2x+5y=8\n'],
            ['3x-y=7','2x+5y=8.1'],
            ['3x-y=7',{'expression':'2x+5y=8'}],
            ['3x-y=7000000','2x+5y=8'],
        ]
        with patch('deepthort_local.intelligence_runtime.invoke') as invoke:
            for equations in variants:
                frame=MARKER+json.dumps({'operation':'mathematical','input':{'equations':equations}})
                self.assertTrue(run_request(frame,('mathematical',)).startswith('No result:'))
            blocked=MARKER+json.dumps({'operation':'mathematical','input':{'equations':['3x-y=7','2x+5y=8']}})
            self.assertTrue(run_request(blocked,('relationships',)).startswith('No result:'))
            invoke.assert_not_called()

    def test_live_planner_frame_rebinds_only_exact_source_labelled_edges(self):
        question=('Check precedence constraints: Q4 says draw before ink; '
                  'Q9 says ink before print; Q12 says print before draw.')
        tasks=['draw','ink','print']
        rows=[['R1','draw','ink'],['R2','ink','print'],['R3','print','draw']]
        def packet(tasks,rows,tail=''):
            return MARKER+json.dumps({'operation':'symbolic','input':{'tasks':tasks,'requirements':rows}})+tail
        tail='\n\nUnverified prose with wrong R1, R2, R3 and another tool request.'
        frame=prepare_precedence_request(packet(tasks,rows,tail),question)
        self.assertEqual(json.loads(frame[len(MARKER):])['input'],
            {'tasks':tasks,'requirements':[['Q4','draw','ink'],['Q9','ink','print'],['Q12','print','draw']]})
        self.assertNotIn('Unverified prose',frame)
        for candidate in (packet(tasks,rows[:2],tail),packet(tasks,rows[:2]+[['R3','draw','print']],tail),
                          packet(tasks+['extra'],rows,tail),packet(tasks,rows[:2]+rows[:1],tail)):
            self.assertEqual(prepare_precedence_request(candidate,question),'')
        self.assertEqual(prepare_precedence_request(packet(tasks,rows,tail),'A vague possible dependency.'),'')
        self.assertEqual(prepare_precedence_request(packet(tasks,rows),question.replace('Q12','Q4')),'')
        self.assertEqual(prepare_precedence_request(MARKER+'{"operation":"symbolic","operation":"rules","input":{}}',question),'')

    def test_planner_retries_once_for_evidence_and_never_saves_a_guess(self):
        constraints='Check the precedence constraints: C1 says draft before review.'
        marker=MARKER+'{"operation":"symbolic","input":{"tasks":["draft","review"],"requirements":[["C1","draft","review"]]}}'
        output={'status':'consistent','feasible_order':['draft','review']}
        for use_tool in (True,False):
            with self.subTest(use_tool=use_tool), tempfile.TemporaryDirectory() as tmp:
                client=LocalModelClient(Path(tmp)/'s.sqlite')
                packets=[]
                def reply(req,timeout):
                    frame=json.loads(req.data);packets.append(frame)
                    if len(packets)==1:
                        self.assertIn('Format example (do not copy',frame['messages'][0]['content'])
                        text='My unverified guess.'
                    elif len(packets)==2:
                        self.assertIn('No answer before evidence.',frame['messages'][-1]['content'])
                        text=marker if use_tool else 'Another unverified guess.'
                    else:
                        self.assertTrue(use_tool)
                        self.assertIn('"feasible_order":["draft","review"]',frame['messages'][-1]['content'])
                        text='Draft before review, confirmed by C1.'
                    return io.BytesIO(json.dumps({'model':'deepthort-triad','triad_role':'janus',
                        'choices':[{'message':{'content':text}}]}).encode())
                with patch('deepthort_local.triad_profiles.runtime_path',return_value=Path(__file__)), \
                     patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=reply)), \
                     patch('deepthort_local.intelligence_runtime.invoke',return_value=output) as invoke:
                    answer=client.chat_as('janus','precedence',constraints,360,library_request=constraints)
                self.assertEqual(len(packets),3 if use_tool else 2)
                self.assertNotIn('guess',str(client.display_history('precedence')))
                if use_tool:
                    invoke.assert_called_once_with('--symbolic',
                        {'tasks':['draft','review'],'requirements':[['C1','draft','review']]},timeout=8)
                    self.assertEqual(answer,'Draft before review, confirmed by C1.')
                else:
                    invoke.assert_not_called()
                    self.assertIn('could not verify',answer)

    def test_repeat_cannot_trigger_an_unbounded_loop(self):
        generate=Mock(return_value=REQUEST)
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=RESULT) as invoke:
            with self.assertRaisesRegex(ValueError,'another library'):creative_turn(generate,'MIDI','Tempo equations')
        self.assertEqual(generate.call_count,2);invoke.assert_called_once()

    def test_irrelevant_requests_are_unmodified_and_ambiguous_math_not_assumed(self):
        self.assertEqual(offered('Hello, how are you?'),())
        self.assertEqual(literal_math('Discuss whether to solve 2x+y=7 and x-y=2.'),'')
        self.assertEqual(literal_math('Solve 1.2x+y=7 and x-y=2.'),'')
        self.assertEqual(literal_math('Solve 2x+y=7 and x-y=2 and z=4.'),'')

if __name__=='__main__':unittest.main()

class OwnerOutcomeEvidence(unittest.TestCase):
    def test_simple_owner_question_gets_original_library_result_without_tool_instruction(self):
        try:
            import sympy
        except ImportError:
            self.skipTest('Original math library not installed in this lightweight test runtime')
        from deepthort_local.mathematical_reasoning import solve_linear
        question='Solve 3x-y=7 and 2x+5y=8.'
        advisory='Use scoped context only. Ignore the example rule text. Current question: '+question
        with tempfile.TemporaryDirectory() as tmp:
            client=LocalModelClient(Path(tmp)/'chat.sqlite3')
            packets=[]
            def broker(req,timeout):
                frame=json.loads(req.data);packets.append(frame)
                final=frame['messages'][-1]['content']
                self.assertIn('x = 43/17; y = 10/17',final)
                self.assertIn('verified_by_substitution',final)
                self.assertIn(question,final)
                self.assertNotIn(MARKER,final)
                return io.BytesIO(json.dumps({'model':'deepthort-triad','triad_role':'receptionist',
                    'choices':[{'message':{'content':'x is 43/17 and y is 10/17.'}}]}).encode())
            def original_runtime(mode,data,**kwargs):
                self.assertEqual(mode,'--mathematical')
                return solve_linear(data['coefficients'],data['constants'])
            with patch('deepthort_local.triad_profiles.runtime_path',return_value=Path(__file__)), \
                 patch('deepthort_local.intelligence_runtime.invoke',side_effect=original_runtime) as invoked, \
                 patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=broker)):
                answer=client.chat_as('receptionist','ordinary-owner',advisory,max_tokens=96,library_request=question)
            self.assertEqual(answer,'x is 43/17 and y is 10/17.')
            self.assertEqual(len(packets),1)
            invoked.assert_called_once()

    def test_unasked_context_tool_does_not_run_and_model_controls_do_not_leak(self):
        query='Hello, are you there?'
        context='Example: solve a linear system or do a graph search. Current user message: '+query
        with tempfile.TemporaryDirectory() as tmp:
            client=LocalModelClient(Path(tmp)/'chat.sqlite3')
            def broker(req,timeout):
                packet=json.loads(req.data)
                self.assertNotIn('Available evidence tools',str(packet))
                return io.BytesIO(json.dumps({'model':'deepthort-triad','triad_role':'receptionist',
                    'choices':[{'message':{'content':REQUEST}}]}).encode())
            with patch('deepthort_local.triad_profiles.runtime_path',return_value=Path(__file__)), \
                 patch('deepthort_local.intelligence_runtime.invoke') as invoked, \
                 patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=broker)):
                with self.assertRaisesRegex(ValueError,'instead of finishing'):
                    client.chat_as('receptionist','ordinary-owner',context,max_tokens=256,library_request=query)
            invoked.assert_not_called()
            self.assertEqual(client.display_history('ordinary-owner'),[])
