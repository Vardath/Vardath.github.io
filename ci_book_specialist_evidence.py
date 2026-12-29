"""Owned modern-language multi-fragment translation acceptance, not general translation quality."""
import hashlib,json,re,unicodedata
from pathlib import Path
from ci_book_translation_evidence import ReportReader
from deepthort_local import translation_specialist as specialist
from deepthort_local.book_translation import _fragments
SOURCES={
'River-Hymn.txt':(
 'Mira carries two red lamps to the river. The western gate is not open. '
 'The keeper asks the travellers to wait until morning. They share three loaves of bread with a stranger. '
 'No one is allowed to cross the bridge tonight. The water is cold and the stones are black. '
 'At sunrise the keeper opens the gate and the travellers return home. '
 'The elder remembers the name Neris, but does not speak that name aloud. '
 'Mira leaves her lamps on the eastern shore and walks home without the stranger.'),
'Ponte-Hymn.txt':(
 'Lea non attraversa il ponte. Il ponte è pericoloso. '
 'La custode porta tre chiavi d’argento al fiume. La porta orientale è chiusa. '
 'Il bambino aspetta sua madre vicino al giardino. Nessuno beve l’acqua fredda. '
 'Al mattino il sacerdote chiama Neris per nome. Il vecchio non dimentica la promessa. '
 'La donna accende due lampade blu. La custode mette le chiavi nella scatola e torna a casa. '
 'Lea trova una lettera sotto la pietra e la legge in silenzio.')
}
FACTS={
'River-Hymn.txt':[(r'\bmira\b',r'\b(?:deux|2)\s+lampes?\s+rouges?'),(r'\bporte\b',r'\b(?:ouest|occidentale)\b',r'\b(?:pas\s+ouverte|fermée)\b'),(r'\b(?:trois|3)\b',r'\b(?:pain|pains|miches)\b'),(r'\bpont\b',r'\b(?:personne|interdit|aucun|pas)\b'),(r'\bneris\b',r'\b(?:pas|ne)\b'),(r'\bmira\b',r'\b(?:laisse|dépose|abandonne)\b',r'\b(?:rive est|orientale|de l[\'’]est)\b')],
'Ponte-Hymn.txt':[(r'\blea\b',r'\bpont\b',r"\b(?:ne|n['’])\b|\bpas\b"),(r'\b(?:trois|3)\b',r'\bclés?\b',r'\bargent\b'),(r'\bporte\b',r'\b(?:porte orientale|porte de l[\'’]est)\b',r'\bfermée\b'),(r'\bneris\b',r'\bnom\b'),(r'\b(?:deux|2)\b',r'\blampes?\b',r'\bbleues?\b'),(r'\blea\b',r'\blettre\b',r'\bsilence\b')]
}


# Independently check every fixture sentence against specific semantic
# landmarks in its own target sentence. Not a general translation metric.
SENTENCE_FACTS={
'River-Hymn.txt':[
    (r'\bmira\b',r'\bporte\b',r'\bdeux lampes rouges\b',r'\brivière\b'),
    (r"\bporte (?:occidentale|ouest|de l['’]ouest)\b",r"\b(?:n['’]est pas ouverte|est fermée)\b"),
    (r'\bgardien\b',r'\bdemande\b',r'\bvoyageurs\b',r'\battendre\b',r'\bmatin\b'),
    (r'\bpartagent\b',r'\btrois pains\b',r'\bétranger\b'),
    (r'\bpersonne\b',r"\bn[\'’]est autorisé\b",r'\btraverser le pont\b',r'\bsoir\b'),
    (r'\beau\b',r'\bfroide\b',r'\bpierres\b',r'\bnoires\b'),
    (r'\blever du soleil\b',r'\bgardien\b',r'\bouvre la porte\b',r'\bvoyageurs\b',r'\brentrent chez eux\b'),
    (r'\baîné\b',r'\bse souvient\b',r'\bneris\b',r'\bne parle pas\b',r'\bhaute voix\b'),
    (r'\bmira\b',r'\blaisse ses lampes\b',r"\brive (?:est|orientale|de l[\'’]est)\b",r'\brentre à la maison\b',r"\bsans l[\'’]étranger\b")],
'Ponte-Hymn.txt':[
    (r'\blea\b',r'\bne traverse pas le pont\b'),
    (r'\bpont\b',r'\bdangereux\b'),
    (r'\bgardienne\b',r'\bapporte\b',r"\btrois clés d[\'’]argent\b",r'\brivière\b'),
    (r"\bporte (?:orientale|de l[\'’]est)\b",r'\bfermée\b'),
    (r'\benfant\b',r'\battend sa mère\b',r'\bprès du jardin\b'),
    (r'\bpersonne ne boit\b',r'\beau froide\b'),
    (r'\bmatin\b',r'\bprêtre\b',r'\bappelle neris par son nom\b'),
    (r'\b(?:vieux|vieillard)\b',r"\bn[\'’]oublie pas la promesse\b"),
    (r'\bfemme\b',r'\ballume deux lampes bleues\b'),
    (r'\bgardienne\b',r'\bmet les clés dans la boîte\b',r'\brentre à la maison\b'),
    (r'\blea\b',r'\btrouve une lettre sous la pierre\b',r'\blit en silence\b')]
}

def verify_sentences(name,prose):
    rows=[s.strip() for s in re.split(r'[.!?]+(?:\s+|$)',prose) if s.strip()]
    expected=SENTENCE_FACTS[name]
    if len(rows)!=len(expected):raise ValueError('Target sentence count differs: '+name)
    for i,(sentence,terms) in enumerate(zip(rows,expected,strict=True),1):
        missing=[index for index,term in enumerate(terms,1) if not re.search(term,sentence)]
        if missing:
            raise ValueError(f'Missing independent sentence evidence: {name} sentence {i}; semantic landmarks {missing}')
    return len(rows)


def verify(root,raw,calls,tools,expected):
    reader=ReportReader();reader.feed(raw.decode('utf8'));reader.close()
    if len(reader.rows)!=len(expected) or len(calls)!=len(expected) or len(tools)!=len(expected):raise ValueError('Missing native fragment or output')
    drafts={}
    for actual,(row,start,end,source),selection,tool in zip(reader.rows,expected,calls,tools,strict=True):
        pair='en-fr' if row['name']=='River-Hymn.txt' else 'it-fr'
        # Report exactly which invariant failed on the fixed synthetic fixture.
        # Keep all checks; do not expose arbitrary source or model output.
        checks={
            'anchor':actual['id']==f"p{row['id']}-{start}",
            'source':actual['pre'][0]==source,
            'selection_source':selection['source']==source,
            'selection_pair':selection['pair']==pair,
            'model_pair':specialist.choice(selection['answer'],('en-fr','it-fr'))==pair,
            'budget':selection['generation'].get('budget_observed') is True,
            'tool_pair':tool['pair']==pair,
            'unreviewed':tool['human_reviewed'] is False,
            'tool_output':actual['pre'][1]==tool['draft'],
            'source_hash':tool['source_sha256']==hashlib.sha256(source.encode()).hexdigest(),
            'archive_hash':tool['archive_sha256']==specialist.PACKS[pair]['archive_sha256'],
            'model_hash':tool['model_sha256']==specialist.PACKS[pair]['files']['model.bin']['sha256'],
            'locator':actual['h2']==f"{row['name']} · {row['locator']}, passage characters {start+1}–{end}",
            'edition_hash':actual['code']==hashlib.sha256((root/row['name']).read_bytes()).hexdigest(),
        }
        failed=[key for key,ok in checks.items() if not ok]
        if failed:
            raise ValueError(f'Exact source anchor, model choice, or specialist output differs: {row["name"]} offset {start}, '+', '.join(failed))
        drafts.setdefault(row['name'],[]).append(actual['pre'][1])
    sentences=0
    for name,fragments in drafts.items():
        prose=unicodedata.normalize('NFC',' '.join(fragments)).casefold()
        if name=='River-Hymn.txt' and re.search(r'\b(?:allume|océan|ocean|mer)\b',prose):raise ValueError('Changed leaving lamps into lighting or invented an ocean')
        if name=='Ponte-Hymn.txt' and (re.search(r'\bne\s+se\s+souvient\s+pas\b',prose) or not re.search(r"\b(?:oublie\s+pas|souviens?\s+de|souvient\s+de|se\s+rappelle)\b",prose)):raise ValueError('Changed polarity of remembering promise')
        for fact in FACTS[name]:
            if not all(re.search(term,prose) for term in fact):raise ValueError('Missing expected fact '+name+': '+repr(fact))
        sentences+=verify_sentences(name,prose)
        if (root/name).read_text('utf8')!=SOURCES[name]:raise ValueError('Original source changed')
    if 'PRIVATE-UNRELATED' in raw.decode():raise ValueError('Unselected work reached report')
    return dict(editions=len(SOURCES),fragments=len(expected),facts=sum(map(len,FACTS.values()))+3,
        native_model_choices=len(calls),actual_specialist_results=len(tools),fixture_sentences_verified=sentences,exact_source_coverage=True,source_unchanged=True,
        report_sha256=hashlib.sha256(raw).hexdigest(),full_book_quality_verified=False,unseen_language_verified=False)

def indexed_expected(library,chat,paths):
    ids=library.attachment_ids(chat,paths)
    return [(row,start,end,source) for batch in library.batches(chat,ids) for row in batch for start,end,source in _fragments(row['body'])]
