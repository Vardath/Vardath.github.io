"""Pinned, source-bound reference aid for classical translation.

Downloads only public reference data from fixed immutable URLs; no text,
attachment, or query is sent to a provider. The corpus is matched locally.
The annotation is supporting evidence, not an authoritative translation.
"""
from __future__ import annotations
import csv,hashlib,itertools,json,os,re,unicodedata,urllib.request,zipfile
from pathlib import Path
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree as ET
from .script_transliteration import devanagari_iast
from .source_security import linked

ROOT=Path(__file__).resolve().parents[1]/'models'/'classical-reference'
PACKS={
 'rigveda-griffith.txt':('https://raw.githubusercontent.com/SanonRa/rigveda-text/1f39c0e3c6930728e45dfa2271e74c8185696b9b/rigveda.txt',1706147,'7f26c8fcb10caf9dce6ebdf4f0cf05678724450a11b975ace47c4656e2b17067'),
 'rigveda.csv':('https://raw.githubusercontent.com/sanskrit-texts/rigveda/a295f6c0e719affe5dcd714b8a490c4b99b4d020/morpho-lexical/rigveda.csv',28910923,'cee551fb32abc19da80b3232c603a51654ab48fafbdc893c5ac3afb1398f434c'),
 'morphhb.zip':('https://codeload.github.com/openscriptures/morphhb/zip/db6c5c9b46b8f39346f10915ddb1a70dcd429901',20856245,'607f76d5def08654c2ef59ac1d318794cec7fcf6c9f3c6c445adfc9d35467c8a'),
 'HebrewStrong.xml':('https://raw.githubusercontent.com/openscriptures/HebrewLexicon/a961acd2be93a96696a3d328b2b01b4ab36d0039/HebrewStrong.xml',2749042,'a628f4f89f8bdaf2483fd3faf1abc8653cc6717758dfc9f24beb7571d9bdd0c4'),
}
SANSKRIT_CREDIT='Hellwig, Hettrich, Modi and Pinkal, Multi-layer Annotation of the Ṛgveda (LREC 2018), CC BY 4.0; https://github.com/sanskrit-texts/rigveda'
GRIFFITH_CREDIT='Ralph T. H. Griffith, The Hymns of the Rigveda, second edition (1896), public-domain translation; Wikisource digital transcription CC BY-SA 3.0, corpus curation Arishinapally Saketh Rayudu (MIT), https://github.com/SanonRa/rigveda-text/tree/1f39c0e3c6930728e45dfa2271e74c8185696b9b'
HEBREW_CREDIT='Open Scriptures Hebrew Bible, Westminster Leningrad Codex; lemma/morphology CC BY 4.0; https://github.com/openscriptures/morphhb. Strong’s public-domain definitions, Open Scriptures transcription CC BY 4.0; https://github.com/openscriptures/HebrewLexicon'
def requested(question):
    if re.search(r'\b(?:what (?:would|will) happen if|what if|if I were to|could I|can I)\b',question,re.I):return None
    if not re.search(r'\b(?:translat(?:e|ion|ing)|literal rendering|word meanings|glosses)\b',question,re.I):return None
    if re.search(r'\b(?:Sanskrit|Rigveda|Ṛgveda|Vedic Sanskrit)\b',question,re.I):return 'sanskrit'
    if re.search(r'\b(?:Biblical Hebrew|ancient Hebrew|Masoretic|Hebrew Bible)\b',question,re.I):return 'hebrew'
    return None

def validated(path,name):
    if not path.is_file() or linked(path) or path.stat().st_size!=PACKS[name][1]:return False
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()==PACKS[name][2]

def prepare(question,root=ROOT):
    """Explicit classical-translation requests may fetch public reference files."""
    kind=requested(question)
    if kind is None:return None
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    if linked(root) or linked(root.parent):raise ValueError('Linked reference cache refused')
    names=('rigveda.csv','rigveda-griffith.txt') if kind=='sanskrit' else ('morphhb.zip','HebrewStrong.xml')
    for name in names:
        p=root/name
        if validated(p,name):continue
        if p.exists() or p.is_symlink():raise ValueError('Existing classical reference failed integrity check')
        url,size,expected=PACKS[name]
        tmp=None
        try:
            with NamedTemporaryFile(dir=root,prefix='reference-',suffix='.part',delete=False) as out:
                tmp=Path(out.name);h=hashlib.sha256();count=0
                with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Cobble classical reference library'}),timeout=35) as r:
                    for block in iter(lambda:r.read(1024*1024),b''):
                        count+=len(block)
                        if count>size:raise ValueError('Classical reference download exceeds exact release size')
                        h.update(block);out.write(block)
                if count!=size or h.hexdigest()!=expected:raise ValueError('Classical reference release digest mismatch')
            if p.exists():
                if not validated(p,name):raise ValueError('Unexpected classical reference cache collision')
            else:os.replace(tmp,p)
        finally:
            if tmp and tmp.exists():tmp.unlink()
    return root

def _skey(text):
    return ''.join(c for c in unicodedata.normalize('NFC',text).casefold().replace('ṁ','ṃ') if c.isalpha() or unicodedata.category(c)=='Mn')

def _hkey(text):
    # Consonants are used for retrieval only; original vocalization and source
    # forms are always retained separately as evidence.
    return ''.join(c for c in unicodedata.normalize('NFD',text) if '\u05d0'<=c<='\u05ea')

def griffith_stanza(path,locator,expected_numbers):
    # A historical translation is a separate interpretive witness. Skip
    # hymns where its numbered verse sequence differs from the source edition.
    try: book,hymn,verse=map(int,locator.split('.'))
    except (ValueError,AttributeError):return None
    active_book=active_hymn=None; rows={}
    with Path(path).open(encoding='utf8') as f:
        for line in f:
            stripped=line.strip()
            if m:=re.fullmatch(r'MANDALA (\d+)',stripped):
                if rows:break
                active_book=int(m[1]);active_hymn=None
            elif m:=re.fullmatch(r'HYMN (\d+)',stripped):
                if rows:break
                active_hymn=int(m[1])
            elif active_book==book and active_hymn==hymn:
                if m:=re.fullmatch(r'(\d+)\. (.{1,1500})',stripped):
                    n=int(m[1])
                    if n in rows:return None
                    rows[n]=m[2]
    if set(rows)!=expected_numbers or verse not in rows:return None
    return {'edition':f'Griffith 1896, {locator}','credit':GRIFFITH_CREDIT,
            'quoted_published_translation':rows[verse],'reference_only':True,
            'numbering_check':'The hymn verse-number set matches the source corpus; compare exact Sanskrit before adopting any reading.'}

def sanskrit(source,path,griffith=None):
    try:reading=devanagari_iast(source)
    except ValueError:reading=source
    target=_skey(reading)
    if not target:return None
    matches=[]; hymn_numbers={}
    with Path(path).open(encoding='utf8',newline='') as f:
        rows=csv.DictReader(f,delimiter='#')
        for key,group in itertools.groupby(rows,key=lambda r:(r['book'],r['chapter'],r['strophe'])):
            data=list(group)
            try:hymn_numbers.setdefault(key[:2],set()).add(int(key[2]))
            except ValueError:pass
            words=[r['word'] for r in data if r['substring_position']=='1']
            if _skey(' '.join(words))!=target:continue
            terms=[]
            for r in data:
                senses=[s.split('~')[0] for s in r.get('synsets','').split('+') if '~' in s]
                row=[r['surface_form'],r['lemma'],r['coarse_pos'],r['case'],r['number'],r['gender'],r['person'],r['tense_mode'],' / '.join(senses[:3])]
                terms.append(row)
            matches.append({'edition':'Ṛgveda '+'.'.join(key),'credit':SANSKRIT_CREDIT,'source_key':'exact stanza','orthographic_IAST':reading,'source_corpus_words':words,
                    'columns':'form, lemma, POS, corpus case, number, gender, person, tense/mood, possible dictionary senses',
                    'grammar':'For noun cases, 1=nominative, 2=vocative, 3=accusative, 4=instrumental, 5=dative, 6=ablative, 7=genitive, 8=locative. Number 1=singular, 2=dual, 3=plural. Person 1=first, 2=second, 3=third. A verb subject may be implicit; do not treat an accusative noun as the subject. The senses are alternatives not context-resolved meanings.','terms':terms})
            if len(matches)>1:return None
    if not matches:return None
    result=matches[0]
    if griffith is not None:
        locator=result['edition'].split()[-1]
        pair=tuple(locator.split('.')[:2])
        comparison=griffith_stanza(griffith,locator,hymn_numbers.get(pair,set()))
        if comparison:result['published_reference_translation']=comparison
    return result

def hebrew(source,archive,lexicon):
    target=_hkey(source)
    if not target:return None
    matches=[]
    with zipfile.ZipFile(archive) as z:
        for i in z.infolist():
            if not re.fullmatch(r'morphhb-[0-9a-f]{40}/wlc/[A-Za-z0-9]+\.xml',i.filename):continue
            if i.file_size>6_000_000:raise ValueError('Unexpected morphology file size')
            tree=ET.fromstring(z.read(i))
            for verse in tree.findall('.//{*}verse'):
                elements=verse.findall('.//{*}w')
                if _hkey(''.join(''.join(e.itertext()) for e in elements))!=target:continue
                matches.append((verse.attrib.get('osisID'),[( ''.join(e.itertext()),e.attrib.get('lemma',''),e.attrib.get('morph','')) for e in elements]))
    if len(matches)!=1:return None
    locator,words=matches[0]
    ids={re.findall(r'\d+',lemma)[-1] for _,lemma,_ in words if re.findall(r'\d+',lemma)}
    entries={}
    for e in ET.parse(lexicon).getroot().findall('{*}entry'):
        key=e.attrib.get('id','').removeprefix('H')
        if key not in ids:continue
        definition=e.find('{*}meaning')
        if definition is None:definition=e.find('{*}usage')
        if definition is not None:entries[key]=' '.join(''.join(definition.itertext()).split())[:220]
    terms=[]
    for form,lemma,morph in words:
        numbers=re.findall(r'\d+',lemma)
        terms.append([form,lemma,morph,entries.get(numbers[-1],'') if numbers else ''])
    return {'edition':locator,'credit':HEBREW_CREDIT,'source_key':'exact consonantal verse, compare original vowel points',
            'columns':'annotated form, Strong lemma number, OSHB morphology, possible dictionary meanings',
            'grammar':'OSHB codes: H Hebrew, C conjunction, T particle, R preposition, N noun, V verb; p participle where appropriate. Dictionary alternatives are not fixed translations.','terms':terms}

def aid(question,records,root=ROOT):
    kind=requested(question)
    if not kind:return []
    root=Path(root)
    sources=('rigveda.csv','rigveda-griffith.txt') if kind=='sanskrit' else ('morphhb.zip','HebrewStrong.xml')
    if not all(validated(root/name,name) for name in sources):return []
    evidence=[]
    for record in records:
        content=record['content']
        result=sanskrit(content,root/'rigveda.csv',root/'rigveda-griffith.txt') if kind=='sanskrit' else hebrew(content,root/'morphhb.zip',root/'HebrewStrong.xml')
        if result:evidence.append({'filename':record['name'],**result})
    return evidence
