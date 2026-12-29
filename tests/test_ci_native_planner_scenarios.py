import copy,json,unittest
from ci_native_planner_scenarios import CASES,verify

class PlannerScenarioEvidence(unittest.TestCase):
    def example(self,kind):
        mode,data,_=CASES[kind]
        if kind=='bayes':
            result={'pyagrum':{'status':'conditional','posterior':2/3},'pgmpy':{'status':'conditional','posterior':2/3}}
            answer={'posterior':'2/3','assumptions_only':True,'causal_claim_verified':False}
        elif kind=='simulation':
            result={'finish':11,'total_wait':6,'jobs':[{'name':'A','start':0,'end':5,'wait':0},{'name':'B','start':1,'end':5,'wait':0},{'name':'C','start':5,'end':7,'wait':4},{'name':'D','start':5,'end':11,'wait':2}]};answer={'finish':11,'total_wait':6,'assumptions_only':True}
        else:
            result={'status':'optimal','schedule':[{'name':k,'start':start,'end':end,'wait':start} for k,start,end in [('A',0,3),('B',3,6),('C',2,4),('D',0,2),('E',4,6)]]}
            answer={'fifo_finish':7,'optimized_finish':6,'feasibility_checked':True,'independent_optimality_verified':False}
        return [{'mode':'--'+mode,'input':data,'result':result}],[{'generation':{'budget_observed':True}}]*2,json.dumps(answer)
    def test_exact_scope_and_native_output_required(self):
        for kind in CASES:
            tools,calls,answer=self.example(kind)
            self.assertEqual(verify(kind,tools,calls,answer),json.loads(answer))
            for invalid in ([],tools*2,[{**tools[0],'input':{}}],[{**tools[0],'mode':'--different'}]):
                with self.assertRaises(ValueError):verify(kind,invalid,calls,answer)
            with self.assertRaises(ValueError):verify(kind,tools,[],answer)
            with self.assertRaises(ValueError):verify(kind,tools,calls,'{}')
    def test_no_unverified_claims_or_wrong_values(self):
        tools,calls,answer=self.example('bayes')
        value=json.loads(answer);value['causal_claim_verified']=True
        with self.assertRaises(ValueError):verify('bayes',tools,calls,json.dumps(value))
        bad=copy.deepcopy(tools);bad[0]['result']['pgmpy']['posterior']=.5
        with self.assertRaises(ValueError):verify('bayes',bad,calls,answer)
        tools,calls,answer=self.example('simulation')
        with self.assertRaises(ValueError):verify('simulation',tools,calls,answer.replace('11','12'))
        tools,calls,answer=self.example('optimization')
        bad=copy.deepcopy(tools);bad[0]['result']['schedule'][1].update(start=0,end=3,wait=0)
        with self.assertRaises(ValueError):verify('optimization',bad,calls,answer)
        value=json.loads(answer);value['independent_optimality_verified']=True
        with self.assertRaises(ValueError):verify('optimization',tools,calls,json.dumps(value))

if __name__=='__main__':unittest.main()
