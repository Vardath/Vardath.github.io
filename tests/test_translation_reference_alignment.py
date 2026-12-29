import hashlib
import unittest
from deepthort_local import multi_source_research as r

class EditionAlignmentTests(unittest.TestCase):
    def test_only_explicit_adjacent_numbered_editions_and_translations(self):
        text='obverse\n1. a [broken] sign\nen: One jar, [damaged]\n2. unmatched\n\nen: not paired\nreverse\n1. two signs\nfr: deux signes\n2. no translation'
        rows=r.aligned_edition_lines(text)
        self.assertEqual(rows,[
            {'source_line':2,'translation_line':3,'section':'obverse','source':'1. a [broken] sign','translation':'en: One jar, [damaged]','reference_only':True},
            {'source_line':8,'translation_line':9,'section':'reverse','source':'1. two signs','translation':'fr: deux signes','reference_only':True}])
    def test_reference_scope_and_no_inferred_claims(self):
        urls=['https://example.org/edition','https://example.net/edition']
        text='obverse\n1. sign\nen: A jar'
        def page(url):
            return {'schema':'janus-webpage-evidence-v1','url':url,'reference_only':True,'content_verified_as_factual':False,
                    'script_executed':False,'links_followed':False,'mime':'text/plain','title':'edition','text':text,
                    'response_sha256':'a'*64,'response_bytes':len(text),'discovered_links':[],
                    'text_sha256':hashlib.sha256(text.encode()).hexdigest()}
        out=r.assemble({'question':'Translate the inscription','urls':urls},[page(url) for url in urls])
        self.assertFalse(out['claims_verified'])
        self.assertFalse(out['source_independence_verified'])
        self.assertEqual(out['distinct_text_count'],1)
        self.assertTrue(out['sources'][0]['aligned_edition_lines'][0]['reference_only'])
        self.assertEqual(out['sources'][1]['duplicate_text_of'],'S1')
    def test_nonadjacent_blank_and_unbounded_expansions_are_not_inferred(self):
        self.assertEqual(r.aligned_edition_lines('1. '+('a'*961)+'\nen: nonsense\n2. one\nother\nen: two'),[])
        self.assertEqual(len(r.aligned_edition_lines('\n'.join('1. sign\nen: jar' for _ in range(120)))),100)

if __name__=='__main__': unittest.main()
