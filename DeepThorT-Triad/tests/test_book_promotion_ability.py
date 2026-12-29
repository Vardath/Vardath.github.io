from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock

from deepthort_local import book_promotion as promotion
from deepthort_local.chat_action_router import resolve,prepare_typed

class BookPromotionTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name).resolve()
        self.today=datetime.now(timezone.utc).date()
        def outlet(id,permission='allowed',topics=None,cost=0,link='reachable',age=0):
            return dict(id=id,name=id,topics=topics or ['mythology'],rules_url=f'https://{id}.example.org/rules',
                rules_excerpt='Illustrative local policy fixture',permission=permission,
                checked_date=str(self.today-timedelta(days=age)),retailer_url='https://books.example.org/title',
                retailer_status=link,cost_minor=cost,currency='AUD',copy_limit=280)
        self.data=dict(book='Fictional study',topics=['mythology','folklore'],outlets=[
            outlet('prohibited','prohibited'),outlet('free'),outlet('paid',cost=3000),
            outlet('unrelated',topics=['football']),outlet('paused',link='failed'),
            outlet('stale',age=8),outlet('unknown','unknown')])
        self.spec=dict(research='research.json',drafts=[dict(outlet='free',copy='A study of myths. https://books.example.org/title'),
            dict(outlet='paid',copy='Discover folklore. https://books.example.org/title')])
        self.research=self.root/'research.json'
        self.research.write_text(json.dumps(self.data),encoding='utf8')
        self.baseline=self.research.read_bytes()

    def prepare(self):
        row=resolve('Plan book promotion from my researched outlets')
        self.assertEqual(row['id'],'tool.book_promotion')
        client=Mock()
        client.chat.return_value=json.dumps({'spec':self.spec,'output':'campaign.json'})
        prepared=prepare_typed(client,'fixture',row,'Plan book promotion from my researched outlets',
                               self.root,paths=('research.json',))
        self.assertIn('REQUIRED PROJECT INPUT: research',client.chat.call_args.args[1])
        (self.root/'spec.json').write_text(json.dumps(prepared['spec']),encoding='utf8')
        return promotion.review(self.root,'spec.json',prepared['output'])

    def test_chat_route_rank_and_real_child(self):
        plan,preview=self.prepare()
        self.assertEqual([(r['outlet'],r['status']) for r in preview['candidates'][:2]],
                         [('free','free_candidate'),('paid','paid_candidate')])
        self.assertTrue(preview['candidates'][1]['requires_spend_approval'])
        for r in preview['candidates'][2:]:self.assertTrue(r['blocked'])
        self.assertFalse(preview['publication_authorized'])
        self.assertFalse(preview['spend_authorized'])
        self.assertFalse(preview['research_independently_verified'])
        self.assertTrue(preview['recheck_live_before_publication'])
        proc=subprocess.run([sys.executable,'-m','deepthort_local.book_promotion','--root',str(self.root),
            '--plan',json.dumps(plan)],capture_output=True,text=True,check=True,timeout=20)
        self.assertFalse(json.loads(proc.stdout)['publication_authorized'])
        self.assertEqual(json.loads((self.root/'campaign.json').read_text()),preview)
        self.assertEqual(self.research.read_bytes(),self.baseline)
        with self.assertRaises(ValueError):promotion.execute(self.root,plan)

    def test_actual_selected_snapshot_is_supplied_to_model(self):
        client=Mock()
        client.chat.return_value=json.dumps({'spec':self.spec,'output':'campaign.json'})
        row=resolve('Plan book promotion from my researched outlets')
        answer=prepare_typed(client,'fixture',row,'Plan book promotion using research.json.',
                             self.root,paths=('research.json',))
        prompt=client.chat.call_args.args[1]
        self.assertEqual(answer['spec']['research'],'research.json')
        for text in ('Fictional study','free_candidate','paid_candidate','permission_prohibited',
                     'https://books.example.org/title','Illustrative local policy fixture','copy_limit'):
            self.assertIn(text,prompt)
        self.assertTrue(prompt.startswith('COBBLE_TYPED_BOOK_PROMOTION'))
        from deepthort_local.chat_action_router import typed_generation_schema
        schema=json.loads(typed_generation_schema([{'role':'user','content':prompt}]))
        self.assertIn('drafts',schema['anyOf'][0]['properties']['spec']['properties'])

    def test_model_body_gets_exact_reviewed_link_within_limit(self):
        client=Mock()
        spec=dict(self.spec,drafts=[{'outlet':'free','copy':'Ancient stories and sacred rivers.'}])
        client.chat.return_value=json.dumps({'spec':spec,'output':'campaign.json'})
        row=resolve('Plan book promotion from my researched outlets')
        prepared=prepare_typed(client,'fixture',row,'Plan book promotion using research.json.',
                               self.root,paths=('research.json',))
        self.assertEqual(prepared['spec']['drafts'][0]['copy'],
                         'Ancient stories and sacred rivers. https://books.example.org/title')
        self.assertIn('max_body_chars',client.chat.call_args.args[1])
        (self.root/'spec.json').write_text(json.dumps(prepared['spec']))
        _,preview=promotion.review(self.root,'spec.json','campaign.json')
        self.assertFalse(next(r for r in preview['candidates'] if r['outlet']=='free')['blocked'])

    def test_explicit_free_only_count_and_bounded_outlet_draft_fallback(self):
        client=Mock()
        client.chat.side_effect=[json.dumps({'spec':dict(self.spec,drafts=[self.spec['drafts'][1]]),'output':'paid.json'}),
                                 json.dumps({'copy':'Explore sacred river stories.'})]
        row=resolve('Plan book promotion from my researched outlets')
        request='Plan book promotion using research.json for the one permitted free outlet. No paid ads.'
        prepared=prepare_typed(client,'fixture',row,request,self.root,paths=('research.json',))
        self.assertEqual(prepared['spec']['drafts'],[{'outlet':'free','copy':'Explore sacred river stories. https://books.example.org/title'}])
        self.assertEqual(client.chat.call_count,2)
        self.assertIn('COBBLE_TYPED_SINGLE_PROMOTION_BODY',client.chat.call_args_list[1].args[1])

    def test_ambiguous_snapshot_and_changed_selection(self):
        other=self.root/'other.json'
        other.write_text(self.research.read_text(),encoding='utf8')
        client=Mock()
        row=resolve('Plan book promotion from my researched outlets')
        response=prepare_typed(client,'fixture',row,'Plan book promotion from my researched outlets',
                               self.root,paths=('research.json','other.json'))
        self.assertIn('exact',response['missing'])
        client.chat.assert_not_called()
        client.chat.return_value=json.dumps({'spec':dict(self.spec,research='other.json'),'output':'campaign.json'})
        with self.assertRaisesRegex(ValueError,'changed the selected'):
            prepare_typed(client,'fixture',row,'Plan book promotion using research.json.',
                          self.root,paths=('research.json','other.json'))

    def test_invalid_snapshot_does_not_reach_model(self):
        self.research.write_text('{}',encoding='utf8')
        client=Mock()
        row=resolve('Plan book promotion from my researched outlets')
        with self.assertRaises(ValueError):
            prepare_typed(client,'fixture',row,'Plan book promotion using research.json',
                          self.root,paths=('research.json',))
        client.chat.assert_not_called()

    def test_unknown_draft_refused(self):
        self.spec['drafts'][0]['outlet']='invented'
        with self.assertRaisesRegex(ValueError,'unobserved'):self.prepare()

    def test_changed_evidence_refused(self):
        plan,_=self.prepare()
        self.research.write_text('{}')
        with self.assertRaises(ValueError):promotion.execute(self.root,plan)
        self.assertFalse((self.root/'campaign.json').exists())

    def test_broken_draft_link_blocked_even_if_outlet_allowed(self):
        self.spec['drafts'][0]['copy']='A study of myths. https://fake.example.org/title'
        _,preview=self.prepare()
        row=next(r for r in preview['candidates'] if r['outlet']=='free')
        self.assertEqual(row['blocked'],['draft_format_or_link_mismatch'])

    def test_link_must_be_complete_and_no_unresearched_link(self):
        good='https://books.example.org/title'
        self.assertTrue(promotion.exact_copy_link('Buy: '+good+'.',good))
        self.assertFalse(promotion.exact_copy_link('Buy: '+good+'-different',good))
        self.assertFalse(promotion.exact_copy_link('Buy: '+good+' https://unrelated.example.org',good))

if __name__=='__main__':unittest.main()
