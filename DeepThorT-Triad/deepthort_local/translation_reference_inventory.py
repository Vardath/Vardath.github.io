"""Detailed offline coverage by source, language identifier and data category.

Counts overlap across sources and code systems. Missing data is not evidence
of a language having no feature. This report deliberately does not score MT.
"""
from contextlib import closing
import sqlite3
from .translation_reference_db import ROOT


def _query(opener,args,sql,fields):
    db=None
    try:
        db=opener(*args)
        if db is None:return {'installed':False,'rows':[]}
        with closing(db):
            return {'installed':True,'rows':[dict(zip(fields,row)) for row in db.execute(sql)]}
    except (sqlite3.Error,ValueError,OSError,TypeError):return {'installed':False,'rows':[],'error':'Unreadable or invalid index'}


def coverage(root=ROOT):
    from . import translation_reference_thesaurus as omw, translation_reference_conceptnet as cn
    from . import translation_reference_grammar as wals, translation_reference_grambank as gb
    from . import translation_reference_phonology as pho, translation_reference_cldf as cldf
    from . import translation_reference_wikipron as wp, translation_reference_glottolog as glotto
    from . import translation_reference_dictionaria as dic, translation_reference_etymdb as etym
    from . import translation_reference_apics as apics, translation_reference_okwu as okwu
    from . import translation_reference_tatoeba as tat, translation_reference_geonames as geo
    from . import translation_reference_lexemes as lex, translation_reference_cldr as cldr
    from . import translation_reference_apertium as apertium, translation_reference_giella as giella
    from . import translation_reference_freedict as freedict, translation_reference_classical as classical
    from . import translation_reference_full as full, translation_reference_editions as editions
    from . import translation_reference_syntax as ud, translation_reference_parallel as parallel
    from .translation_reference_db import coverage as lexical_coverage
    result={'schema':1,'warning':'Counts overlap; identifiers are source-specific; installed coverage is not translation accuracy.'}
    result['lexical_packs']=lexical_coverage(root)
    from . import translation_reference_slq as slq
    result['slq_wordlists']=slq.coverage(root)
    from . import translation_reference_panlex as panlex
    result['panlex']=panlex.coverage(root)
    result['glottolog_catalogue']=_query(glotto._open,(root,),'SELECT iso,id,name,level FROM language ORDER BY level,id',('iso','glottocode','name','level'))
    result['full_english_edition']=_query(full._open,(root,),'SELECT code,category,n FROM stats ORDER BY code,category',('language','category','records'))
    result['wiktionary_editions']=editions.coverage(root,per_language=True)
    result['syntax_corpora']=ud.coverage(root)
    from . import translation_reference_naija_ud as naija_ud
    result['naija_ud_aligned']=_query(naija_ud._open,(root,), 'SELECT pack,COUNT(*) FROM example GROUP BY pack ORDER BY pack', ('corpus_file','paired_examples'))
    result['aligned_parallel']={n:_query(parallel._open,(n,root),'SELECT COUNT(*) FROM example',('sentence_pairs',)) for n in parallel.SOURCES}
    result['wordnet']=_query(omw._open,(root,),'''SELECT l.code,l.id,(SELECT COUNT(*) FROM synset s WHERE s.lexicon=l.id),(SELECT COUNT(*) FROM sense f WHERE f.lexicon=l.id) FROM lexicon l ORDER BY l.code,l.id''',('language','lexicon','synsets','form_senses'))
    # Work from one source URI endpoint at a time; directed counts intentionally
    # remain separate rather than falsely reporting unique concepts.
    result['conceptnet']={}
    for col in ('a','b'):
        lang=f"substr(substr({col},4),1,instr(substr({col},4),'/')-1)"
        item=_query(cn._open,(root,),f'SELECT {lang},r,COUNT(*) FROM edge GROUP BY 1,2 ORDER BY 1,2',('language','relation','assertions'))
        for row in item['rows']:row['relation']=cn.RELATIONS[row['relation']]
        result['conceptnet'][('source_endpoint' if col=='a' else 'target_endpoint')]=item
    result['wals']=_query(wals._open,(root,),'''SELECT l.iso,l.id,l.name,COUNT(f.id) FROM language l LEFT JOIN feature f ON f.language=l.id GROUP BY l.id ORDER BY l.iso,l.id''',('iso','variety','name','grammar_observations'))
    result['grambank']=_query(gb._open,(root,),'''SELECT l.iso,l.glottocode,l.id,l.name,COUNT(o.id) FROM (SELECT id,iso,glotto AS glottocode,name FROM language) l LEFT JOIN observation o ON o.language=l.id GROUP BY l.id ORDER BY l.iso,l.id''',('iso','glottocode','variety','name','grammar_observations'))
    result['okwu']=_query(okwu._open,(root,),"SELECT language,owner_source,COUNT(*) FROM example GROUP BY language,owner_source ORDER BY language,owner_source",('iso','publisher_provenance','paired_examples'))
    result['apics']=_query(apics._open,(root,),"SELECT l.iso,l.glotto,l.id,l.name,l.parent,(SELECT COUNT(*) FROM observation o WHERE o.language=l.id),(SELECT COUNT(*) FROM example e WHERE e.language=l.id AND e.primary_text<>'' AND e.translation<>'') FROM language l ORDER BY l.id",('iso','glottocode','variety','name','parent_variety','grammar_observations','paired_publisher_examples'))
    result['dictionaria']={name:_query(dic._open,(name,root),'''SELECT l.iso,l.glottocode,l.name,(SELECT COUNT(*) FROM entry e WHERE e.language=l.id),(SELECT COUNT(*) FROM sense s JOIN entry e ON s.entry=e.id WHERE e.language=l.id),(SELECT COUNT(*) FROM example) FROM language l''',('iso','glottocode','name','entries','senses','examples_in_dictionary')) for name in dic.sources()}
    for name,item in result['dictionaria'].items():
        item['reverse_gloss_languages']=_query(dic._open,(name,root),"SELECT language,COUNT(*),COUNT(DISTINCT sense) FROM reverse_gloss GROUP BY language ORDER BY language",('definition_language','links','indexed_senses'))['rows']
        item['indexed_example_languages']=_query(dic._open,(name,root),"SELECT language,COUNT(*),COUNT(DISTINCT example) FROM example_form GROUP BY language ORDER BY language",('language','links','indexed_examples'))['rows']
    result['etymdb']=_query(etym._open,(root,),'SELECT lang,COUNT(*),SUM(searchable) FROM word GROUP BY lang ORDER BY lang',('language','source_lexemes','searchable_lexemes'))
    result['word_pronunciations']=_query(wp._open,(root,),'SELECT language,script,variant,filtered,SUM(records) FROM pack GROUP BY language,script,variant,filtered ORDER BY language,script,variant',('iso','script','variant','filtered','pronunciation_records'))
    result['phonology']=_query(pho._open,(root,),'''SELECT i.iso,i.glottocode,i.language,COUNT(DISTINCT i.id),COUNT(s.inventory) FROM inventory i LEFT JOIN segment s ON s.inventory=i.id GROUP BY i.iso,i.glottocode,i.language ORDER BY i.iso,i.glottocode''',('iso','glottocode','language','inventories','phoneme_records'))
    result['comparative']={n:_query(cldf._open,(n,root),'''SELECT l.iso,l.glotto,l.id,l.name,COUNT(f.id) FROM languages l LEFT JOIN forms f ON f.language=l.id GROUP BY l.id ORDER BY l.iso,l.id''',('iso','glottocode','variety','name','forms')) for n in cldf.sources()}
    from . import translation_reference_eldamo as eldamo
    result['eldamo']=_query(eldamo._open,(root,),"""SELECT l.code,l.name,COUNT(e.code) FROM language l LEFT JOIN entry e ON e.code=l.code GROUP BY l.code ORDER BY l.code""",('stage_code','language_stage','lexical_records'))
    result['eldamo']['warning']='Constructed-language lexical evidence; distinct historical and Neo stages, not a complete grammar or translation guarantee.'
    from . import translation_reference_klingon as klingon
    result['klingon']=_query(klingon._open,(root,),"SELECT section,COUNT(*) FROM entry GROUP BY section ORDER BY section",('section','lexical_records'))
    result['klingon']['gloss_languages']=_query(klingon._open,(root,),"SELECT language,COUNT(*) FROM gloss GROUP BY language ORDER BY language",('language','gloss_links'))
    result['klingon']['warning']='Case-sensitive lexical evidence, not validated sentence translation; extra entries have mixed provenance.'
    from . import translation_reference_linku as linku, translation_reference_lojban as lojban, translation_reference_komusan as komusan, translation_reference_navi as navi
    result['linku']=_query(linku._open,(root,),"SELECT section,COUNT(*) FROM entry GROUP BY section ORDER BY section",('usage_category','lexical_records'))
    result['linku']['gloss_languages']=_query(linku._open,(root,),"SELECT language,COUNT(*) FROM gloss GROUP BY language ORDER BY language",('language','gloss_links'))
    result['linku']['glyphs']=_query(linku._open,(root,),"SELECT COUNT(*) FROM glyph",('ucsur_links',))
    result['linku']['warning']='Community data, not validated translation; derived data CC BY-SA 4.0; usage categories distinguish established from experimental words.'
    result['lojban']=_query(lojban._open,(root,),"SELECT section,COUNT(*) FROM entry GROUP BY section ORDER BY section",('source_section','records'))
    result['lojban']['gloss_languages']=_query(lojban._open,(root,),"SELECT language,COUNT(*) FROM gloss GROUP BY language ORDER BY language",('language','gloss_links'))
    from . import translation_reference_lensisku as lensisku
    result['lojban']['lensisku']=_query(lensisku._open,(root,),"SELECT section,COUNT(*) FROM entry GROUP BY section ORDER BY section",('word_type','exported_definitions'))
    result['lojban']['lensisku']['keywords']=_query(lensisku._open,(root,),"SELECT kind, COUNT(*) FROM keyword GROUP BY kind ORDER BY kind",('kind','indexed_keywords'))
    result['lojban']['warning']='Historic LLG files and pinned English Lensisku positive-score best definitions; experimental, obsolete and draft entries are labelled. Not validated sentence translations.'
    from . import translation_reference_volapuk_history as volapuk
    result["volapuk_historical"]=volapuk.coverage(root)
    from . import translation_reference_revo as revo
    result["revo"]=_query(revo._open,(root,),"SELECT lang,COUNT(*),SUM(context=0),SUM(context=1),SUM(original='') FROM translation GROUP BY lang ORDER BY lang",("language","translation_records","direct_records","contextual_records","empty_text_records"))
    result["revo"]["scopes"]=_query(revo._open,(root,),"SELECT COUNT(*),COUNT(DISTINCT article) FROM scope",("sense_and_article_scopes","articles"))
    result["revo"]["relations"]=_query(revo._open,(root,),"SELECT COUNT(*) FROM relation",("semantic_reference_links",))
    result["revo"]["warning"]="Complete pinned Reta Vortaro source, GPL-2.0; contextual and empty-text records distinguished, examples omitted from derived index; not verified sentence translation."
    from . import translation_reference_ido as ido
    result['ido']=_query(ido._open,(root,),"SELECT direction,COUNT(*),SUM(recovered) FROM article GROUP BY direction ORDER BY direction",('direction','articles','recovered_source_articles'))
    result['ido']['aliases']=_query(ido._open,(root,),"SELECT direction,COUNT(*),COUNT(DISTINCT original),SUM(recovered) FROM alias GROUP BY direction ORDER BY direction",('direction','lookup_records','distinct_keys','recovered_keys'))
    from . import translation_reference_ido_grammar as ido_grammar
    result['ido']['grammar']=ido_grammar.coverage()
    result['ido']['warning']='Historical 1924 Dyer dictionary, both directions, exact StarDict data including recovered gaps; not a complete current Ido or verified translation.' 
    result['komusan']=_query(komusan._open,(root,),"SELECT section,COUNT(*) FROM entry GROUP BY section ORDER BY section",('word_class','published_entries'))
    result['komusan']['gloss_languages']=_query(komusan._open,(root,),"SELECT language,COUNT(*) FROM gloss GROUP BY language ORDER BY language",('language','gloss_links'))
    result['komusan']['candidate_records']=_query(komusan._open,(root,),"SELECT COUNT(*) FROM candidate",('excluded_candidate_records',))
    result['komusan']['warning']='Complete pinned author dictionary snapshot; language still developing, candidate records excluded from lexical evidence; no verified sentence translation.'
    result['navi']=_query(navi._open,(root,), "SELECT chapter,revision,records,phrases FROM source ORDER BY chapter",('chapter','source_revision','lexical_records','excluded_phrases'))
    result['navi']['glosses']=_query(navi._open,(root,), "SELECT COUNT(*) FROM gloss",('gloss_links',))
    result['navi']['grammar']=_query(navi._open,(root,), "SELECT chapter,revision,COUNT(*) FROM grammar GROUP BY chapter,revision ORDER BY chapter",('chapter','source_revision','sections'))
    from . import translation_reference_wiki_appendix as appendix
    result["wiki_appendix"]={"installed":appendix.ready(),"records":appendix.verify() if appendix.ready() else {},"warning":"Complete selected Wiktionary appendix snapshots; not complete constructed languages or verified sentence translation."}
    result['navi']['warning']="Wikibooks community-source records and some uncertain forms; CC BY-SA 4.0 index; not complete current Na'vi or validated sentence translation."

    result['tatoeba']=_query(tat._open,(root,),'''SELECT lang,COUNT(*) FROM sentence GROUP BY lang ORDER BY lang''',('language','sentences'))
    result['geonames']=_query(geo._open,(root,),'''SELECT lang,COUNT(*) FROM alias GROUP BY lang ORDER BY lang''',('language','name_aliases'))
    result['wikidata_lexemes']=_query(lex._open,(root,),'''SELECT code,COUNT(*),COUNT(DISTINCT lexeme) FROM form GROUP BY code ORDER BY code''',('language','forms','distinct_lexemes'))
    result['cldr']=_query(cldr._open,(root,),'''SELECT l.locale,p.category,COUNT(*) FROM label l JOIN path p ON p.id=l.path GROUP BY l.locale,p.category ORDER BY l.locale,p.category''',('locale','category','labels'))
    result['apertium']={n:_query(apertium._open,(n,root),'SELECT lang,target,COUNT(*) FROM lookup GROUP BY lang,target ORDER BY lang,target',('source','target','form_links')) for n in apertium.sources()}
    result['giellalt']={n:_query(giella._open,(n,root),'SELECT target,COUNT(*) FROM form GROUP BY target ORDER BY target',('target','form_links')) for n in giella.sources()}
    result['freedict']={n:_query(freedict._open,(n,root),'SELECT COUNT(*) FROM entry',('entries',)) for n in freedict.sources()}
    from . import translation_reference_judson_grammar as judson
    result['bundled_historical_burmese_grammar']=judson.coverage()
    from . import translation_reference_thai_runtime as thai_runtime
    result['thai_runtime']=thai_runtime.coverage()
    result['classical']={}
    for name,spec in classical.sources().items():
        if spec['format']=='dbnary-ontolex':
            item=_query(classical._open,(name,root),'SELECT file,statements,nodes FROM file_audit ORDER BY file',('source_file','statements','node_records'))
            item['lookup_links']=_query(classical._open,(name,root),'SELECT lang,COUNT(*) FROM term GROUP BY lang',('language','links'))['rows']
            item['typed_statements']=_query(classical._open,(name,root),'SELECT j.key,SUM(j.value) FROM file_audit f,json_each(f.types) j GROUP BY j.key ORDER BY j.key',('rdf_type','statements'))['rows']
            item.update(language=spec['language'],category='complete DBnary edition snapshot; publisher graph, including exolexica and morphology',publisher_validation_defects=spec.get('publisher_validation_defects',{}),publisher_compound_tag_repairs=spec.get('repair_compound_tag_files',[]))
            result['classical'][name]=item
            continue
        if spec['format']=='th-volubilis':
            item=_query(classical._open,(name,root),'SELECT COUNT(*) FROM row',('rows',))
            item['columns']=_query(classical._open,(name,root),'SELECT name,n FROM column_count ORDER BY name',('column','records'))['rows']
            item['lookup_links']=_query(classical._open,(name,root),'SELECT lang,COUNT(*) FROM term GROUP BY lang',('language','links'))['rows']
            item.update(language='th',category='Thai-headword multilingual publisher dictionary rows')
            result['classical'][name]=item
            continue
        if spec['format']=='is-wordweb':
            item=_query(classical._open,(name,root),"SELECT type,COUNT(*) FROM node GROUP BY type UNION ALL SELECT 'Form',COUNT(*) FROM form",('category','records'))
            for row in item['rows']:row['language']='is'
            item.update(language='is',category='typed RDF graph source descriptions')
            result['classical'][name]=item
            continue
        item=_query(classical._open,(name,root),'SELECT file,COUNT(*) FROM entries GROUP BY file ORDER BY file',('file','records'))
        category={'pali-grammar':'grammar','slp1-thesaurus':'synonym-group source verse','aes-context':'editor-annotated sentence','mtaac-archive':'attested corpus token','vedaweb-context':'annotated Vedic token','oshb-context':'annotated Biblical token','oshb-lexicon':'historical lexical entry and cross-reference','hellwig-rigveda':'multi-layer Rigveda annotated token/argument','historical-asv':'historical published English verse','historical-griffith':'historical published English verse','historical-muller':'historical published English verse group','pali-dhammapada-root':'Pali canonical source verse','cedict':'Chinese-English lexical article','canto':'Cantonese-English lexical article','canto-readings':'Cantonese pronunciation record, not translation','african-wordnet':'source-scoped lexical entry or synset, not bilingual alignment','alt-parallel':'aligned published sentence record or explicitly excluded source row','talpco':'aligned sentence with speaker, addressee and pronoun annotations','sadilar-morph':'attested token, lemma, morphology and part of speech','salt-parallel':'aligned multilingual sentence (partition retained)','mow-semantic':'same-language semantic group','historical-ocr':'historical page OCR, unverified','historical-edd':'historical English dialect OCR blocks, unverified','avestan-peterson':'published transliterated Avestan surface annotation or bracketed reference','bosworth-toller':'historical Anglo-Saxon dictionary entry (deleted rows archived, not searchable)','wikidir-variants':'Wikipedia article title and unverified spelling variant mappings','historical-abinal':'historical Malagasy–French dictionary page OCR, unverified','historical-steere':'historical grammar and bidirectional vocabulary page OCR, unverified','mwspc-register':'publisher curated written/spoken pair','my-wiktionary-native':'native dictionary word and part of speech','is-idioms':'published bilingual idiom and context','is-pronunciation':'overlapping dialect tables and phonetic mappings'}.get(spec['format'],'lexical article')
        for row in item['rows']:row.update(language=spec['language'],category=category)
        item.update(language=spec['language'],category=category)
        if spec["format"]=="bislama-spelling":
            item["category"]="publisher bilingual dictionary entry, both directions; name and grammar class retained"
            item["lookup_links"]=_query(classical._open,(name,root),"SELECT (SELECT COUNT(DISTINCT term) FROM forms),(SELECT COUNT(DISTINCT term) FROM mentions), (SELECT COUNT(*) FROM mentions)",("bislama_keys","english_keys","reverse_links"))["rows"]
        if spec["format"]=="is-pronunciation":
            item["tables"]=_query(classical._open,(name,root),"SELECT json_extract(gloss,'$.table'),COUNT(*),SUM(json_type(gloss,'$.ipa')='null') FROM entries GROUP BY 1",("table","records","unknown_ipa"))["rows"]
        if spec["format"]=="historical-edd":
            item["annotations"]=_query(classical._open,(name,root),"SELECT SUM(json_extract(gloss,'$.line_count')),SUM(json_array_length(gloss,'$.headword_candidates')) FROM entries",("ocr_lines","unverified_headword_candidates"))["rows"]
        if spec["format"]=="historical-abinal":
            item["annotations"]=_query(classical._open,(name,root),"SELECT COUNT(*),SUM(json_extract(gloss,'$.word_count')),SUM(json_array_length(gloss,'$.lines')),SUM(json_array_length(gloss,'$.headword_candidates')) FROM entries",("scan_pages","ocr_words","ocr_lines","unverified_headword_candidates"))["rows"]
        if spec["format"]=="historical-steere":
            item["annotations"]=_query(classical._open,(name,root),"SELECT json_extract(gloss,'$.direction'),COUNT(*),SUM(json_extract(gloss,'$.word_count')),SUM(json_array_length(gloss,'$.headword_candidates')) FROM entries GROUP BY 1",("direction","pages","ocr_words","unverified_headword_candidates"))["rows"]
        if spec["format"] in {"alt-parallel","talpco"}:
            item["annotations"]=_query(classical._open,(name,root),"SELECT json_extract(gloss,'$.language'),COUNT(*),SUM(json_extract(gloss,'$.usable')) FROM entries GROUP BY 1",("language","source_rows","usable_rows"))["rows"]
        if spec["format"]=="salt-parallel":
            item["partitions"]=_query(classical._open,(name,root),"SELECT json_extract(gloss,'$.partition'),COUNT(*) FROM entries GROUP BY 1",("partition","rows"))["rows"]
        if spec["format"]=="talpco":
            item["interpersonal"]=_query(classical._open,(name,root),"SELECT json_extract(gloss,'$.language'),SUM(json_type(gloss,'$.annotations.speaker') IS NOT NULL),SUM(json_type(gloss,'$.annotations.addressee') IS NOT NULL),SUM(json_type(gloss,'$.annotations.lexical') IS NOT NULL),SUM(json_type(gloss,'$.annotations.pronoun_spans') IS NOT NULL) FROM entries GROUP BY 1",("language","speaker","addressee","lexical","pronoun_spans"))["rows"]
        if spec["format"]=="african-wordnet":
            item["annotations"]=_query(classical._open,(name,root),"SELECT json_extract(gloss,'$.entry_language'),json_extract(gloss,'$.record'),COUNT(*) FROM entries GROUP BY 1,2",("language","kind","records"))["rows"]
        if spec["format"]=="aed-lexicon":
            item["gloss_languages"]=_query(classical._open,(name,root),
                "SELECT substr(term,5,instr(substr(term,5),':')-1),COUNT(*) FROM mentions WHERE term LIKE 'aed:%' GROUP BY 1",
                ("definition_language","reverse_gloss_links"))["rows"]
        if spec["format"]=="aes-context":
            item["annotations"]=_query(classical._open,(name,root),
                """SELECT SUM(json_extract(gloss,'$.token_count')),
                    SUM(json_extract(gloss,'$.complete_hieroglyph_tokens')),
                    SUM(json_extract(gloss,'$.has_editor_translation')) FROM entries""",
                ("tokens","complete_hieroglyph_tokens","editor_translated_sentences"))["rows"]
            item["lookup_links"]=_query(classical._open,(name,root),"SELECT COUNT(*) FROM mentions",("links",))["rows"]
        if spec["format"]=="hellwig-rigveda":
            item["annotations"]=_query(classical._open,(name,root),"SELECT json_extract(gloss,'$.annotation_layer'),COUNT(*),SUM(json_extract(gloss,'$.incomplete')) FROM entries GROUP BY 1",("layer","entries","incomplete_rows"))["rows"]
        if spec["format"]=="oshb-context":
            item["annotations"]=_query(classical._open,(name,root),
                "SELECT json_extract(gloss,'$.entry_language'),COUNT(*),COUNT(DISTINCT json_extract(gloss,'$.verse')) FROM entries GROUP BY 1",("language","tokens","verses"))["rows"]
            item["lookup_links"]=_query(classical._open,(name,root),"SELECT COUNT(*) FROM mentions",("links",))["rows"]
        if spec["format"]=="oshb-lexicon":
            item["annotations"]=_query(classical._open,(name,root),"SELECT file,COUNT(*) FROM entries GROUP BY 1",("file","entries"))["rows"]
        if spec["format"]=="vedaweb-context":
            item["annotations"]=_query(classical._open,(name,root),
                "SELECT COUNT(DISTINCT json_extract(gloss,'$.verse')),SUM(json_extract(gloss,'$.has_german_gloss')) FROM entries",("verses","german_glossed_tokens"))["rows"]
            item["lookup_links"]=_query(classical._open,(name,root),"SELECT COUNT(*) FROM mentions",("links",))["rows"]
        if spec["format"]=="mtaac-archive":
            item["annotations"]=_query(classical._open,(name,root),
                """SELECT json_extract(gloss,'$.annotation_origin'),
                    SUM(json_extract(gloss,'$.has_morphology')), COUNT(*) FROM entries GROUP BY 1""",
                ("annotation_origin","annotated_tokens","all_tokens"))["rows"]
            item["lookup_links"]=_query(classical._open,(name,root),"SELECT COUNT(*) FROM mentions",("links",))["rows"]
        result['classical'][name]=item
    return result
