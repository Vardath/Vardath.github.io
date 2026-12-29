import json
from unittest import TestCase
from cobble import reasoning_tools as tools

class ReasoningTools(TestCase):
    def invoke(self,name,**fields):
        return tools.parse_request(tools.PREFIX+json.dumps({'tool':name,'input':fields}),(name,))['result']

    def test_exact_conversion_and_linear_independent_substitution(self):
        convert=self.invoke('convert_units',value=25,source='mi',target='km')
        self.assertEqual(convert['decimal'],'40.2336')
        self.assertEqual(self.invoke('convert_units',value=98.6,source='f',target='c')['exact'],'37')
        system=self.invoke('solve_linear',matrix=[[2,1],[1,-1]],rhs=[7,2])
        self.assertEqual([p['exact'] for p in system['solution']],['3','1'])
        self.assertTrue(system['verified_by_substitution'])
        with self.assertRaises(ValueError):
            self.invoke('solve_linear',matrix=[[1,1],[2,2]],rhs=[1,2])

    def test_recurrence_leap_and_independent_dependency_order(self):
        result=self.invoke('calendar_occurrence',anchor='2028-01-31T07:30:00+10:00',cadence='month',index=1)
        self.assertEqual(result['occurrence'],'2028-02-29T07:30:00+10:00')
        cyclic=self.invoke('dependency_order',nodes=['review','edit'],edges=[['review','edit'],['edit','review']])
        self.assertFalse(cyclic['acyclic'])
        valid=self.invoke('dependency_order',nodes=['review','compile','test'],edges=[['compile','test'],['review','compile']])
        self.assertEqual(valid['order'],['review','compile','test'])

    def test_no_unoffered_tools_urls_arbitrary_execution_or_duplicate_json(self):
        self.assertEqual(tools.offered('Discuss portfolio options'),())
        self.assertEqual(tools.offered('Convert 6 miles to km.'),('convert_units',))
        with self.assertRaises(ValueError):
            tools.parse_request('COBBLE_TOOL {"tool":"shell","input":{"cmd":"cat secret"}}',('convert_units',))
        with self.assertRaises(ValueError):
            tools.parse_request('COBBLE_TOOL {"tool":"convert_units","tool":"shell","input":{}}',('convert_units',))
        with self.assertRaises(ValueError):
            self.invoke('convert_units',value='https://example.org',source='mi',target='m')

    def test_explicit_literals_bypass_model_transcription_reliably(self):
        questions=[
            ('Convert exactly 25 mi (miles) to km, please.','convert_units'),
            ('Solve the linear system with coefficient matrix [[2,1],[1,-1]] and rhs [7,2].','solve_linear'),
            ('Give the dependency order for nodes ["review","compile","test"] and edges [["review","compile"],["compile","test"]].','dependency_order'),
        ]
        for text,expected in questions:
            with self.subTest(text=text):
                self.assertEqual(tools.explicit_evidence(text,tools.offered(text))['tool'],expected)
        question='Find the dependency order for my existing project.'
        self.assertIsNone(tools.explicit_evidence(question,tools.offered(question)))
