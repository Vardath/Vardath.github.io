"""Owned modern-language multi-fragment translation acceptance, not general translation quality."""
import hashlib,json,re,unicodedata
from pathlib import Path
from ci_book_translation_evidence import ReportReader
from deepthort_local import translation_specialist as specialist
from deepthort_local.triad_profiles import ALL_PROFILES
from deepthort_local.book_translation import _fragments,_parse,_check_names,_aligned_sentences
SOURCES={
'Winter-Depot.txt':(
 'Nora keeps four green bottles in the wooden cupboard. The northern window is closed. '
 'The fisherman asks the children to return before sunset. They give five apples to a hungry woman. '
 'Nobody may open the small chest during the night. The floor is wet and the walls are white. '
 'At noon the gardener opens the window and the children enter the room. '
 'The woman remembers the name Orel, but never writes that name on paper. '
 'Nora leaves her bottles in the cupboard and walks to the market alone.'),
'Archivio.txt':(
 'Lino non vende il manoscritto. Il manoscritto è molto antico. '
 'La maestra porta quattro libri di storia nella scuola. La finestra meridionale è aperta. '
 'Il ragazzo aspetta suo padre davanti alla biblioteca. Nessuno tocca il vaso di vetro. '
 'A mezzogiorno il medico chiama Orel per nome. Il vecchio non dimentica la data. '
 'La ragazza compra tre candele gialle. La maestra mette i libri sul tavolo e torna a casa. '
 'Lino trova una moneta sotto la sedia e la mette nella tasca.')
}
SENTENCE_FACTS={
'Winter-Depot.txt':[
 (r'\bnora\b',r'\b(?:garde|conserve)\b',r'\b(?:quatre|4) bouteilles? vertes?\b',r'\b(?:armoire|placard)\b',r'\bbois\b'),
 (r'\bfenêtre\b',r'\b(?:nord|septentrionale)\b',r'\bfermée\b'),
 (r'\bpêcheur\b',r'\bdemande\b',r'\benfants\b',r'\b(?:rentrer|revenir|retourner)\b',r'\b(?:coucher du soleil|crépuscule)\b'),
 (r'\bdonnent\b',r'\b(?:cinq|5) pommes\b',r'\bfemme\b',r'\b(?:affamée|faim)\b'),
 (r'\b(?:personne|aucun)\b',r'\b(?:ne|interdit)\b',r'\b(?:ouvrir|ouvre)\b',r'\bpetit coffre\b',r'\bnuit\b'),
 (r'\b(?:sol|plancher)\b',r'\b(?:mouillé|humide)\b',r'\bmurs\b',r'\bblancs\b'),
 (r'\bmidi\b',r'\bjardinier\b',r'\bouvre\b',r'\bfenêtre\b',r'\benfants\b',r'\b(?:entrent|pénètrent)\b',r'\b(?:pièce|chambre|salle)\b'),
 (r'\bfemme\b',r'\b(?:se souvient|se rappelle)\b',r'\borel\b',r'\bjamais\b',r'\b(?:écrit|écrire)\b',r'\bpapier\b'),
 (r'\bnora\b',r'\b(?:laisse|dépose)\b',r'\bbouteilles\b',r'\b(?:armoire|placard)\b',r'\bmarché\b',r'\bseule\b')],
'Archivio.txt':[
 (r'\blino\b',r'\bne vend pas\b',r'\bmanuscrit\b'),
 (r'\bmanuscrit\b',r'\btrès ancien\b'),
 (r'\b(?:maîtresse|enseignante|institutrice|professeur(?:e)?)\b',r'\b(?:porte|apporte|amène)\b',r'\b(?:quatre|4) livres\b',r'\bhistoire\b',r'\bécole\b'),
 (r'\bfenêtre\b',r'\b(?:sud|méridionale)\b',r'\bouverte\b'),
 (r'\bgarçon\b',r'\battend\b',r'\bpère\b',r'\bdevant\b',r'\bbibliothèque\b'),
 (r'\bpersonne ne touche\b',r'\bvase\b',r'\bverre\b'),
 (r'\bmidi\b',r'\bmédecin\b',r'\bappelle\b',r'\borel\b',r'\bnom\b'),
 (r'\b(?:vieux|vieillard|homme âgé)\b',r"\bn['’]oublie pas\b",r'\bdate\b'),
 (r'\b(?:fille|jeune fille)\b',r'\bachète\b',r'\b(?:trois|3) (?:bougies|chandelles) jaunes\b'),
 (r'\b(?:maîtresse|enseignante|institutrice|professeur(?:e)?)\b',r'\bmet\b',r'\blivres\b',r'\bsur la table\b',r'\b(?:rentre|retourne)\b',r'\b(?:maison|chez elle)\b'),
 (r'\blino\b',r'\btrouve\b',r'\b(?:pièce|monnaie)\b',r'\bsous la chaise\b',r'\bmet\b',r'\bpoche\b')]
}
FACTS={name:tuple(rows[i] for i in (0,1,3,4,7,8)) for name,rows in SENTENCE_FACTS.items()}

def verify_sentences(name,prose):
    rows=[s.strip() for s in re.split(r'[.!?]+(?:\s+|$)',prose) if s.strip()]
    expected=SENTENCE_FACTS[name]
    if len(rows)!=len(expected):raise ValueError('Target sentence count differs: '+name)
    for i,(sentence,terms) in enumerate(zip(rows,expected,strict=True),1):
        missing=[index for index,term in enumerate(terms,1) if not re.search(term,sentence)]
        if missing:
            raise ValueError(f'Missing independent sentence evidence: {name} sentence {i}; semantic landmarks {missing}')
    return len(rows)


class SpecialistReportReader(ReportReader):
    def handle_starttag(self,tag,attrs):
        super().handle_starttag(tag,attrs)
        if self.article is not None and tag in ('p','h3'):
            self.article.setdefault(tag,[]).append('')
            self.field=tag
    def handle_data(self,data):
        if self.article is not None and self.field in ('p','h3'):
            self.article[self.field][-1]+=data
        else:super().handle_data(data)


def _native_draft(r,role):
    if r.get('role')!=role or r.get('revision')!=ALL_PROFILES[role][2] or r['generation'].get('budget_observed') is not True:return None
    try:status,draft,note=_parse(r['answer'])
    except ValueError:return None
    return draft if status=='draft' and draft else None

def _aligned_review_evidence(source,raw,rendered,reviews,blind):
    import itertools
    originals,machine,output=map(_aligned_sentences,(source,raw,rendered))
    if len(originals)<2 or not len(originals)==len(machine)==len(output):return set()
    # Reconstruct the actual whole-passage blind draft, including the
    # production fallback's exact joined source-aligned native responses.
    candidates=set(blind)
    alternatives=[]
    for original in originals:
        values=[]
        for r in reviews:
            if r.get('kind')!='blind' or r.get('data')!={'target':'French','source':original,'parent_source':source}:continue
            if r.get('role')!='janus' or r.get('revision')!=ALL_PROFILES['janus'][2] or r['generation'].get('budget_observed') is not True:continue
            try:status,draft,note=_parse(r['answer'])
            except ValueError:continue
            if status!='untranslated' and draft and len(_aligned_sentences(draft))==1:values.append(draft)
        alternatives.append(sorted(set(values)))
    if all(alternatives):
        candidates.update(' '.join(rows) for rows in itertools.product(*alternatives))
    hashes=set()
    for candidate in candidates:
        parts=_aligned_sentences(candidate)
        if len(parts)!=len(originals):continue
        if all(any(r['kind']=='postedit' and _native_draft(r,'receptionist')==v
          and r['data']=={'target':'French','source':o,'machine_draft':m,'independent_draft':d,'parent_source':source,'sentence_index':i}
          for r in reviews) for i,(o,m,d,v) in enumerate(zip(originals,machine,parts,output,strict=True))):
            hashes.add(hashlib.sha256(candidate.encode()).hexdigest())
    return hashes


def verify(root,raw,calls,tools,expected,reviews):
    reader=SpecialistReportReader();reader.feed(raw.decode('utf8'));reader.close()
    if len(reader.rows)!=len(expected) or len(calls)!=len(expected) or len(tools)!=len(expected):raise ValueError('Missing native fragment or output')
    drafts={}
    for actual,(row,start,end,source),selection,tool in zip(reader.rows,expected,calls,tools,strict=True):
        pair='en-fr' if row['name']=='Winter-Depot.txt' else 'it-fr'
        # Report exactly which invariant failed on the fixed synthetic fixture.
        # Keep all checks; do not expose arbitrary source or model output.
        relevant=[r for r in reviews if r['kind']=='postedit' and r['data'].get('source')==source]
        blind=[]
        for candidate in reviews:
            if (candidate['kind']!='blind' or candidate.get('role')!='janus'
                    or candidate.get('revision')!=ALL_PROFILES['janus'][2]
                    or candidate['generation'].get('budget_observed') is not True
                    or candidate['data']!={'target':'French','source':source}):continue
            try:status,draft,note=_parse(candidate['answer'])
            except ValueError:continue
            if status!='untranslated' and draft:blind.append(draft)
        valid=[]
        for review in relevant:
            try:
                status,draft,note=_parse(review['answer'])
            except ValueError:continue
            alt=review['data'].get('independent_draft')
            if (status=='draft' and review.get('role')=='receptionist'
                    and review.get('revision')==ALL_PROFILES['receptionist'][2]
                    and review['generation'].get('budget_observed') is True
                    and alt in blind
                    and review['data']=={'target':'French','source':source,'machine_draft':tool['draft'],'independent_draft':alt}
                    and draft==actual['pre'][1]):
                valid.append(review)
        raw_hash=hashlib.sha256(tool['draft'].encode()).hexdigest()
        matching_notes=[p for p in actual.get('p',[]) if 'original draft SHA-256 '+raw_hash in p
                        and tool['archive_sha256'] in p and any('Independent source-only draft SHA-256 '+hashlib.sha256(s.encode()).hexdigest() in p for s in blind) and 'Local model reviewed the draft against its source; not human-verified.' in p]
        aligned=_aligned_review_evidence(source,tool['draft'],actual['pre'][1],reviews,blind)
        aligned_notes=[p for p in actual.get('p',[]) if 'original draft SHA-256 '+raw_hash in p and tool['archive_sha256'] in p and any('Independent source-only draft SHA-256 '+h in p for h in aligned) and 'Independent source-aligned review; not human-verified.' in p]
        checks={
            'complete_draft':'French: draft' in actual.get('h3',[]),
            'anchor':actual['id']==f"p{row['id']}-{start}",
            'source':actual['pre'][0]==source,
            'selection_source':selection['source']==source,
            'selection_pair':selection['pair']==pair,
            'model_pair':specialist.choice(selection['answer'],('en-fr','it-fr'))==pair,
            'budget':selection['generation'].get('budget_observed') is True,
            'tool_pair':tool['pair']==pair,
            'unreviewed':tool['human_reviewed'] is False,
            'actual_review_output':bool(valid) or aligned,
            'raw_provenance':len(matching_notes)==1 or (aligned and len(aligned_notes)==1),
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
        if name=='Winter-Depot.txt' and re.search(r'\b(?:bouteilles? rouges?|fenêtre du sud|ne se souvient pas|avec un ami)\b',prose):raise ValueError('Contradictory bottle, direction, memory or companion evidence')
        if name=='Archivio.txt' and (re.search(r'\b(?:manuscrit moderne|fenêtre du nord|sud[- ](?:ouest|est)|ne se souvient pas|bougies? bleues?)\b',prose) or not re.search(r"\bn['’]oublie pas la date\b",prose)):raise ValueError('Contradictory age, direction, memory or candle evidence')
        for fact in FACTS[name]:
            if not all(re.search(term,prose) for term in fact):raise ValueError('Missing expected fact '+name+': '+repr(fact))
        sentences+=verify_sentences(name,prose)
        if (root/name).read_text('utf8')!=SOURCES[name]:raise ValueError('Original source changed')
    if 'PRIVATE-UNRELATED' in raw.decode():raise ValueError('Unselected work reached report')
    return dict(variant='winter-depot-archive-v1',editions=len(SOURCES),fragments=len(expected),facts=sum(map(len,FACTS.values()))+3,
        native_model_choices=len(calls),actual_specialist_results=len(tools),actual_postedit_fragments=len(expected),fixture_sentences_verified=sentences,exact_source_coverage=True,source_unchanged=True,
        report_sha256=hashlib.sha256(raw).hexdigest(),full_book_quality_verified=False,unseen_language_verified=False)

def indexed_expected(library,chat,paths):
    ids=library.attachment_ids(chat,paths)
    return [(row,start,end,source) for batch in library.batches(chat,ids) for row in batch for start,end,source in _fragments(row['body'])]
