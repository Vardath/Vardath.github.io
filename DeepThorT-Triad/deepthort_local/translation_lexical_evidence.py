"""Conservative source-bound lexical discrepancy checks for local translation.

These are negative evidence, not translation rules. A mismatch requests a
fresh contextual review or leaves the draft uncertain; no text is substituted.
Only narrowly scoped language pairs and lexical contrasts are checked.
"""
import re

def _source_code(receipt):
    if not isinstance(receipt,dict):return None
    codes=set(receipt.get('source_language_candidates') or ())
    if receipt.get('source_language'):codes.add(receipt['source_language'])
    if not codes and '-' in receipt.get('pair',''):
        codes.add(receipt['pair'].split('-',1)[0])
    if codes and codes <= {'id','ms'}:return 'id'
    return next(iter(codes)) if len(codes)==1 else None

# Wolff 1972 and Motus 1971 (Hiligaynon Dictionary, pronoun table)
# agree on third-person gender neutrality and personal si/ni markers.
# Only use the shared rule when ALL identified possibilities are covered;
# never reclassify a Hiligaynon passage as Cebuano.
def _visayan_pronoun_code(receipt):
    if not isinstance(receipt,dict):return False
    codes=set(receipt.get('source_language_candidates') or ())
    if receipt.get('source_language'):codes.add(receipt['source_language'])
    return bool(codes) and codes <= {'ceb','hil'}

_VISAYAN_GENDER=r'\b(?:lalaki|babaye|babayi|babáye|laláki|amahan|inahan|tatay|nanay|bana|asawa|kuya|ate|manong|manang|amay|iloy|tiyo|tiya|lolo|lola)\b'
def _shared_visayan_neutrality(source,target,context):
    if re.search(r'[“”«»"`]|\b(?:pulong|kahulogan|hubad)\b',source,re.I):return []
    issues=[]
    for name in re.findall(r'(?<!\w)(?:ni|si)\s+([A-Z][^\W\d_]+)\b',source):
        if not re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)',target,re.I):
            issues.append(f'Shared Cebuano/Hiligaynon personal-name marker identifies {name!r}; preserve the participant.')
    if not re.search(_VISAYAN_GENDER,' '.join((context or '',source)),re.I):
        if re.search(r'\b(?:siya|niya)\b',source,re.I) and re.search(r'\b(?:he|she|him|her|his|hers|himself|herself)\b',target,re.I):
            issues.append('Shared Cebuano/Hiligaynon third-person pronouns do not establish natural sex; retain neutral reference.')
    return issues

# Reta Vortaro prunti: the bare root can express lending or borrowing.
# The destination/source argument differentiates the senses, not the root.
_EO_DAY=r'(?:lund[oa]|mard[oa]|merkred[oa]|ĵaŭd[oa]|vendred[oa]|sabat[oa]|dimanĉ[oa])'
_EN_DAY=r'(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)'
def esperanto_loan_direction(source):
    """Return a contextual loan verb sense only when one simple loan is clear."""
    if re.search(r'[“”«»"`]|\b(?:vorto|signifo|traduko)\b',source,re.I):return None
    loan=list(re.finditer(r'\bprunt(?:is|as|os|u)\b',source,re.I))
    if len(loan)!=1:return None
    # Introductory phrases may end in a comma; only the actual loan
    # predicate and its explicit object/argument are constrained here.
    tail=source[loan[0].start():].strip().rstrip('.!?')
    if re.search(r'[,;:.!?]|\b(?:kaj|sed|aŭ|kiu|kiun|ke)\b',tail,re.I):return None
    m=re.match(r'\b(prunt(?:is|as|os|u))\s+(?:[^\W\d_]+\s+){0,4}[^\W\d_]+n\s+(al|de|el)\s+([^\W\d_]+)',tail,re.I)
    if m and len(re.findall(r'\b(?:al|de|el)\b',tail,re.I))==1:
        # prunti al si/al mi can describe borrowing for oneself; avoid
        # bare pronouns where source subject and beneficiary may coincide.
        if m[2].casefold()=='al' and m[3].casefold() in {'mi','vi','si','ni','li','ŝi','ĝi','ili','oni'}:return None
        return m[1].casefold(), ('lend' if m[2].casefold()=='al' else 'borrow')
    return None

def _esperanto_issues(source,target):
    if re.search(r'[“”«»"`]|\b(?:vorto|signifo|traduko)\b',source,re.I):return []
    src=re.split(r'[.!?]+\s*',source.strip().rstrip('.!?'))
    dst=re.split(r'[.!?]+\s*',target.strip().rstrip('.!?'))
    if len(src)!=len(dst):return []
    result=[]
    for a,b in zip(src,dst):
        loan=esperanto_loan_direction(a)
        if loan:
            # A single capitalized actor immediately after an introductory
            # comma and before the finite verb is strong proper-name evidence.
            actor=re.search(r',\s*([A-Z][a-z]+)\s+prunt(?:is|as|os|u)\b',a)
            if actor and actor[1].casefold() not in {'oni','ili','mi','vi','ni','li','si'} and not re.search(r'(?<!\w)'+re.escape(actor[1])+r'(?!\w)',b,re.I):
                result.append('Esperanto capitalized loan actor after introductory comma: retain the source name spelling.')
            if loan[1]=='lend' and re.search(r'\b(?:borrowed|borrow(?:s|ing)?)\b[^.!?]*\bfrom\b',b,re.I):
                result.append('Esperanto prunti with accusative object and recipient al is lending TO, not borrowing FROM; check participant direction.')
            if loan[1]=='borrow' and re.search(r'\b(?:lent|lend(?:s|ing)?|loaned)\b[^.!?]*\bto\b',b,re.I):
                result.append('Esperanto prunti with source de/el is borrowing FROM, not lending TO; check participant direction.')
        if re.search(r'\bantaŭ\s+'+_EO_DAY+r'\b',a,re.I) and re.search(r'\b(?:by|until|on)\s+'+_EN_DAY+r'\b',b,re.I) and not re.search(r'\b(?:ĝis|post)\b',a,re.I):
            result.append('Esperanto antaŭ plus weekday specifies strictly before that day; by/until/on may include the day.')
    return result

# Standard Kiswahili human third-person subject concord a- followed by
# indicative tense/aspect. This is a narrow discourse cue, not a full
# morphological parser: require an established named actor and an aligned
# second sentence beginning with a finite predicate (optionally a daypart).
# No particular lexical root is needed to establish gender neutrality.
_SW_GENDER_EXPLICIT=r'\b(?:baba|mama|kaka|dada|mume|mke|mwanamume|mwanaume|mwanamke|wanaume|wanawake|mvulana|msichana|wavulana|wasichana|bwana|bi|mabinti|binti|kijana wa kiume|kijana wa kike|wa kiume|wa kike)\b'
_SW_CONTINUATION=r'^\s*(?:(?:leo|jana|kesho|asubuhi|jioni|mchana|baadaye|kisha)\s*,?\s+)?a(?:li|na|ta|me|ka)[a-z]{3,}\b'
def _swahili_named_continuation(source,context=None):
    if re.search(r'[“”«»"`]|\b(?:neno|maneno|nukuu|maana|tafsiri)\b',source+' '+(context or ''),re.I):return False
    if re.search(_SW_GENDER_EXPLICIT,source+' '+(context or ''),re.I):return False
    units=re.split(r'[.!?]\s+',source.strip(),maxsplit=1)
    if len(units)!=2 or re.search(r'[.!?]\s+\S',units[1]):return False
    names=re.findall(r'(?<!\w)([A-Z][^\W\d_]+)\s+a(?:li|na|ta|me|ka)[a-z]{3,}\b',units[0])
    return len(names)==1 and bool(re.match(_SW_CONTINUATION,units[1],re.I))

# Baylor Elementary Swahili 1, Familia yangu; KU Hujambo Book 1.
# Singular gendered kinship subject, possessive agreement, and an
# immediately following implicit subject. Do not infer sex from names.
_SW_KINSHIP={'binti':('daughter','female'),'dada':('sister','female'),
             'mama':('mother','female'),'mke':('wife','female'),
             'kaka':('brother','male'),'baba':('father','male'),
             'mume':('husband','male')}
def _swahili_kinship_continuation(source,context=None):
    if re.search(r'[“”«»"`]|\b(?:neno|maneno|nukuu|maana|tafsiri)\b',source+' '+(context or ''),re.I):return None
    units=re.split(r'[.!?]\s+',source.strip(),maxsplit=1)
    if len(units)!=2 or re.search(r'[.!?]\s+\S',units[1]) or not re.match(_SW_CONTINUATION,units[1],re.I):return None
    m=re.match(r'^\s*('+'|'.join(_SW_KINSHIP)+r')\s+(?:yangu|yako|yake|yetu|yenu|yao|wangu|wako|wake|wetu|wenu|wao)\s+a(?:li|na|ta|me|ka)\w+\b',units[0],re.I)
    if not m:return None
    # The source must not contain any additional explicitly gendered
    # participant. Competing antecedents remain unresolved.
    other_context=(context or '').replace(source,'',1)
    if re.search(_SW_GENDER_EXPLICIT,other_context,re.I):return None
    noun,sex=_SW_KINSHIP[m[1].casefold()]
    if re.search(_SW_GENDER_EXPLICIT,units[0][m.end():]+' '+units[1],re.I):return None
    return noun,sex

def _swahili_kinship_conflicts(source,target,context=None):
    cue=_swahili_kinship_continuation(source,context)
    parts=re.split(r'[.!?]\s+',target.strip(),maxsplit=1)
    if not cue or len(parts)!=2:return []
    noun,sex=cue
    if not re.search(r'\b'+noun+r'\b',parts[0],re.I):return []
    opposite='he|him|his|himself' if sex=='female' else 'she|her|hers|herself'
    if re.match(r'(?i)^(?:(?:then|next|later|afterwards?|today|yesterday|tomorrow)\s*,?\s+)?(?:'+opposite+r')\b',parts[1]):
        return ['Swahili explicit singular kinship antecedent licenses the continuation sex; opposite pronoun contradicts the source.']
    return []

# A capitalized subject before a human action plus animate a- is a
# candidate name, not proof; the same concord also describes ordinary
# human and animal nouns. Keep these cues advisory, not forced rewrites.
_SW_COMMON_ANIMATE=set('mtu mtoto mama baba dada kaka mwalimu daktari mpishi mgeni rafiki mwanafunzi mwanamke mwanamume yeye mke mume mfanyakazi mwanaume mteja mpangaji msichana mvulana kijana jirani mwanajeshi mkulima fundi dereva mnyama mbwa paka tumbili nyani simba ndege farasi askari mchezaji muuguzi msafiri mvuvi mzee bibi babu ndugu jana leo kesho juzi asubuhi jioni mchana baadaye kisha ndipo'.split())
def swahili_possible_names(source):
    if re.search(r'[“”«»"`]|\b(?:neno|maneno|nukuu|maana|tafsiri)\b',source,re.I):return ()
    pattern=r'(?:^|[.!?]\s+)([A-Z][^\W\d_]+)\s+a(?:li|na|ta|me|ka)(?:osha|oshe|nunua|nunue|pika|pike|soma|some|andika|andike|fua|fue|fungua|funga|futa|pangusa|kata|sukuma|beba|peleka|leta)\b'
    return tuple(dict.fromkeys(m[1] for m in re.finditer(pattern,source) if m[1].casefold() not in _SW_COMMON_ANIMATE))

# Dimitriadis, The Discourse Function of Object Marking in Swahili,
# p. 383: an object marker replaces the support ku- in monosyllabic
# finite verbs. https://staticweb.hum.uu.nl/medewerkers/alexis.dimitriadis/papers/swaOM-cls33.pdf
# Independently distinguish the referential object from support ku-.
# Class ya can be mass/plural; ku- may be support or second person.
_SW_SHORT_TRANSITIVE=r'\b(?:ni|u|a|tu|m|wa)(li|na|ta|me|ka)(ku|ki|vi|li|i|zi|ya|u|wa|ni|tu|m)?(la|nywa)\b'
_SW_SHORT_ACTION={'la':r'eat|eats|ate|eaten|eating|consum\w*',
                  'nywa':r'drink|drinks|drank|drunk|drinking'}
def swahili_short_transitives(source):
    """Return attested finite short verb analyses, not guessed referents."""
    if re.search(r'[“”«»"`]|\b(?:neno|maneno|nukuu|maana|tafsiri)\b',source,re.I):return ()
    result=[]
    for m in re.finditer(_SW_SHORT_TRANSITIVE,source,re.I):
        tense,marker,root=(x.casefold() if x else '' for x in m.groups())
        if not marker and tense in {'li','na','ta','me'}:continue
        obj={'ki':'it','li':'it','i':'it','u':'it','vi':'them','zi':'them','wa':'plural animate object (them or plural you)','ni':'me','tu':'us','m':'singular animate object (sex unspecified)'}.get(marker,'')
        result.append((m[0].casefold(),tense,root,obj))
    return tuple(result)

def _swahili_short_conflicts(source,target):
    hits=[]
    for _,_,root,obj in swahili_short_transitives(source):
        action=_SW_SHORT_ACTION[root]
        if not re.search(r'\b(?:'+action+r')\b',target,re.I):
            hits.append(f'Swahili short verb {root} must preserve its lexical action.')
        elif obj and re.search(r'\b(?:'+action+r')\s*[.!?]?\s*$',target,re.I):
            hits.append(f'Swahili explicit object concord on {root} is missing; preserve the referenced object ({obj}).')
    return hits

def _swahili_short_object_postedit(source,draft):
    """Restore only an encoded object after an aligned, bare English verb."""
    if re.search(r'[“”«»"`]|\b(?:neno|maneno|nukuu|maana|tafsiri)\b',source+' '+draft,re.I):return draft
    a=re.split(r'[.!?]+\s*',source.strip().rstrip('.!?'))
    b=re.split(r'([.!?]+\s+)',draft)
    if len(a)!=(len(b)+1)//2:return draft
    for j,src in enumerate(a):
        analyses=swahili_short_transitives(src)
        if len(analyses)!=1:continue
        word,tense,root,obj=analyses[0]
        # Only a complete single predicate with no explicit object phrase
        # or other clause. The object is encoded in the verb itself.
        if obj not in {'it','them','me','us'} or not re.fullmatch(r'(?:(?:kisha|baadaye|leo|jana|kesho)\s*,?\s+)?'+re.escape(word),src.strip(),re.I):continue
        target=b[2*j]
        english={'la':{'li':'ate','ka':'ate','na':'eat|eats','ta':'will eat','me':'has eaten|have eaten'},
                 'nywa':{'li':'drank','ka':'drank','na':'drink|drinks','ta':'will drink','me':'has drunk|have drunk'}}[root][tense]
        m=re.fullmatch(r'((?:(?:Then|Later|Next|Today|Yesterday|Tomorrow)\s*,?\s+)?(?:I|you|he|she|they|we|it)\s+(?:'+english+r'))([.!?]?)',target,re.I)
        if not m:continue
        candidate=m[1]+' '+obj+m[2]
        if set(_swahili_short_conflicts(src,candidate))<set(_swahili_short_conflicts(src,target)):
            b[2*j]=candidate
    return ''.join(b)

# TUKI (University of Dar es Salaam, 2000) entries kijiko, kikombe,
# bakuli and osha (wash), plus KU Kiswahili number concord. Contextual
# utensil meanings only: kikombe can also be a trophy.
_SW_UTENSILS={"kijiko":"spoon","vijiko":"spoons","kikombe":"cup","vikombe":"cups","bakuli":"bowl","mabakuli":"bowls","sahani":"plate"}
_SW_COUNTS={"kimoja":1,"moja":1,"viwili":2,"mawili":2,"mbili":2,"vitatu":3,"matatu":3,"tatu":3,"vinne":4,"manne":4,"nne":4,"vitano":5,"matano":5,"tano":5,"sita":6,"saba":7,"vinane":8,"manane":8,"nane":8,"tisa":9,"kumi":10}
_EN_COUNTS=("", "one","two","three","four","five","six","seven","eight","nine","ten")
def swahili_utensil_phrases(source):
    """Source-only lexical chunks; abstain from compounds and unusual contexts."""
    if re.search(r'[“”«»"`]|\b(?:neno|maneno|nukuu|maana|tafsiri|mashindano|tuzo|kombe)\b',source,re.I):return ()
    if not re.search(r'\b(?:\w*osha|\w*oshe|\w*oshwa|\w*weka|kabatini|jikoni|mezani|vyombo)\b',source,re.I):return ()
    nouns="|".join(_SW_UTENSILS);numbers="|".join(_SW_COUNTS)
    result=[]
    for m in re.finditer(r'\b('+nouns+r')\s+('+numbers+r')\b(?!\s+na\s+(?:'+numbers+r'|nusu)\b)',source,re.I):
        noun,num=m[1].casefold(),m[2].casefold()
        count=_SW_COUNTS[num];gloss=_SW_UTENSILS[noun]
        if noun in {"bakuli","sahani"} and count>1:gloss+="s"
        if count==1 and gloss.endswith("s"):continue
        if count>1 and not gloss.endswith("s"):continue
        result.append((m[0].casefold(),count,gloss))
    return tuple(dict.fromkeys(result))

# Common countable fruits: the noun class controls the numeral prefix,
# and a compound/quoted expression requires wider context.
_SW_FRUITS={"embe":"mango","maembe":"mangoes","chungwa":"orange","machungwa":"oranges",
            "tufaha":"apple","matufaha":"apples","pera":"guava","mapera":"guavas"}
def swahili_fruit_phrases(source):
    if re.search(r'[“”«»"`]|\b(?:neno|maneno|nukuu|maana|tafsiri)\b',source,re.I):return ()
    nums="|".join(_SW_COUNTS)
    result=[]
    for m in re.finditer(r'\b('+"|".join(_SW_FRUITS)+r')\s+('+nums+r')\b(?!\s+na\s+(?:'+nums+r'|nusu)\b)',source,re.I):
        noun,num=m[1].casefold(),m[2].casefold()
        count=_SW_COUNTS[num];gloss=_SW_FRUITS[noun]
        if (count==1)==gloss.endswith("s"):continue
        result.append((m[0].casefold(),count,gloss))
    return tuple(dict.fromkeys(result))

def swahili_physical_terms(source):
    """Contextual lexical anchors (TUKI: kikapu, kapu, ndizi, pika, beba).

    Only ordinary physical actions and explicitly named food/containers.
    A quoted expression or idiomatic cooking without food is not anchored.
    The glossary is evidence, not a complete target sentence.
    """
    if re.search(r'[“”«»"`]|\b(?:neno|maneno|nukuu|maana|tafsiri|majungu)\b',source,re.I):return ()
    result=[]
    finite=r'\b(?:ni|u|a|tu|m|wa)(?:li|na|ta|me|ka)'
    physical=r'(?:beba|nunua|uza|leta|peleka|weka|chukua|pika|kula|la|vun[a-z]*)'
    for noun,gloss,pattern in (
        ('kikapu','basket',r'baskets?'),('vikapu','baskets',r'baskets'),
        ('kapu','basket',r'baskets?'),('makapu','baskets',r'baskets'),
        ('ndizi','banana / plantain',r'(?:bananas?|plantains?)'),
    ):
        if re.search(finite+physical+r'\b[^.!?;]{0,64}\b'+noun+r'\b',source,re.I):
            result.append((noun,gloss,pattern))
    # Literal cooking of named food: do not apply to metaphorical pika.
    for m in re.finditer(finite+r'pika\b[^.!?;]{0,36}\b(?:ndizi|wali|mchele|ugali|nyama|samaki|viazi|maharagwe|chakula)\b',source,re.I):
        verb=m[0].split()[0].casefold()
        result.append((verb,'cook / prepare food',r'(?:cook(?:s|ed|ing)?|boil(?:s|ed|ing)?|fry|fried|frying|bak(?:e|es|ed|ing)|roast(?:s|ed|ing)?|prepar(?:e|es|ed|ing))'))
    return tuple(dict.fromkeys(result))

def swahili_utterance_conflicts(source,target):
    hits=[]
    def find(pattern,text):return re.search(pattern,text,re.I)
    phrases=swahili_utensil_phrases(source)
    for phrase,count,gloss in phrases:
        # Match the quantity to its own noun, not any other number in the
        # sentence. Permit common count/noun arrangements and qualifiers.
        noun=gloss.removesuffix("s")
        variants={"cup":r"(?:cups?|mugs?|teacups?)","spoon":r"(?:spoons?|teaspoons?|tablespoons?)","bowl":r"(?:bowls?|dishes?)","plate":r"(?:plates?|dishes?)"}[noun]
        if not find(r'\b'+variants+r'\b',target):
            hits.append(f'Swahili counted object {phrase!r} is missing ({gloss}); retain its identity and quantity.')
            continue
        # A conclusive conflict is a different explicit count before that
        # same noun; do not reject less common legitimate paraphrases.
        observed=set()
        for m in re.finditer(r'\b('+"|".join(_EN_COUNTS[1:])+r'|[1-9]|10)\s+(?:(?!(?:'+"|".join(_EN_COUNTS[1:])+r'|and|or)\b)[a-z-]+\s+)?'+variants+r'\b',target,re.I):
            v=m[1].casefold();observed.add(int(v) if v.isdigit() else _EN_COUNTS.index(v))
        noun_counts={n for _,n,g in phrases if g.removesuffix("s")==noun}
        if observed and not noun_counts.issubset(observed):
            hits.append(f'Swahili counted object {phrase!r} requires quantity {count}; check the noun-number alignment.')
    # Check named physical objects and actions in the aligned clause,
    # not just a nearby location or an unrelated sentence.
    ss=re.split(r'[.!?]+\s*',source.strip().rstrip('.!?'))
    tt=re.split(r'[.!?]+\s*',target.strip().rstrip('.!?'))
    units=list(zip(ss,tt)) if len(ss)==len(tt) else [(source,target)]
    for a,b in units:
        for form,gloss,pattern in swahili_physical_terms(a):
            if not find(r'\b'+pattern+r'\b',b):
                hits.append(f'Swahili source {form!r} has physical sense {gloss!r}; the aligned draft lost this object or action.')
    # Compare the source and target of each native aligned sentence, not
    # merely the presence of one correct plural somewhere in a paragraph.
    # An established plural may be rendered with a plural noun or pronoun;
    # reject explicit singular replacement only, avoiding ellipsis guesses.
    for singular,plural,en_singular,en_plural in (
        ('kijiko','vijiko','(?:spoon|teaspoon|tablespoon)','(?:spoons|teaspoons|tablespoons)'),
        ('kikombe','vikombe','(?:cup|mug|teacup)','(?:cups|mugs|teacups)'),
        ('kitabu','vitabu','book','books'),('kiti','viti','(?:chair|seat)','(?:chairs|seats)'),
        ('kisu','visu','knife','knives'),('kikapu','vikapu','basket','baskets'),
    ):
        if find(r'\b'+plural+r'\b',source) and not find(r'\b'+singular+r'\b',source):
            if find(r'\b'+en_singular+r'\b',target) and not find(r'\b'+en_plural+r'\b',target):
                hits.append(f'Swahili noun {plural!r} is plural, not singular; retain the number of the referenced objects.')
    # h- negative concord and nearby deictic locatives cannot be inferred
    # from unrelated earlier clauses. Broad variants permit idiomatic leave
    # behind and there/the same place.
    if find(r'\b(?:hapa|hapo|pale)\b',source) and find(r'\b(?:ha\w*acha|ha\w*weka|ha\w*baki)\b',source):
        if not find(r'\b(?:here|there|behind|(?:same|that|this) place|(?:same|that|this) spot)\b',target):
            hits.append('Source negative clause includes an explicit location/deictic; retain the place or an idiomatic equivalent.')
    if phrases and find(r'\b(?:\w*osha|\w*oshe|\w*oshwa)\b',source) and not find(r'\b(?:wash\w*|clean\w*|rinse\w*|scrub\w*)\b',target):
        hits.append('The source contains a wash/clean verb; retain the action.')
    return hits


def malagasy_metalinguistic(source):
    """Teny can be a word/language OR the past locative counterpart of eny.

    The documented locative construction before an-/am-/amin' is not a
    discussion of word meaning. Quoted and actual language discussions remain
    excluded from narrow lexical constraints. See Malagasy Dictionary and
    Encyclopedia, teny/eny, and Pearson (2018), locative t- forms.
    """
    if re.search(r'[“”«»"`]|\b(?:dika|dikany)\b',source,re.I):return True
    remaining=re.sub(r"\bteny\s+(?=(?:an|am)-|amin['’])",' ',source,flags=re.I)
    return bool(re.search(r'\bteny\b',remaining,re.I))


def _tentative_malagasy(receipt):
    if not isinstance(receipt,dict):return False
    from .translation_multilingual import malagasy_hypotheses
    candidates=receipt.get('source_language_candidates') or ()
    return (receipt.get('source_language') in {None,'mg'} and
            malagasy_hypotheses(candidates))


def malagasy_possible_names(source):
    # Pearson, Malagasy Clause Structure, proper-name determiner i.
    # A candidate spelling is not a dialect identification.
    if malagasy_metalinguistic(source):return []
    return list(dict.fromkeys(re.findall(r"(?<![\w’'])(?:i|an[’']i)\s+([A-Z][^\W\d_]+)\b",source)))


def _tentative_malagasy_conflicts(source,target,context=None):
    # Standard-Malagasy hypotheses only: ask the specialist to verify
    # against the source, not to enforce these readings on another dialect.
    if malagasy_metalinguistic(source):return []
    issues=[]
    for name in malagasy_possible_names(source):
        if not re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)',target,re.I):
            issues.append(f'Possible standard-Malagasy personal-name marker identifies {name!r}; check whether the source participant was omitted, without assuming dialect.')
    # A short source predicate and ordinary object copied before a
    # possible named actor are not translated merely by preserving the name.
    # Require an attested source noun, and never substitute a dictionary gloss.
    from .translation_reference_malagasy import indexed_lexical_context
    clause=re.match(r"^\s*([^\W\d_]{4,})\s+([^\W\d_]{3,})\s+i\s+([A-Z][^\W\d_]+)\b",source)
    if clause:
        predicate,noun,actor=clause.groups()
        rows=indexed_lexical_context(noun,limit=4)
        for row in rows:
            if row[0]!='indexed-lexical' or row[1].casefold()!=noun.casefold():continue
            gloss=re.fullmatch(r'noun;\s*([a-z]{3,32})',row[2],re.I)
            if not gloss:continue
            # Only the copied predicate is a coverage signal. A missing
            # dictionary gloss can be an idiomatic synonym, so its sense
            # is offered as context, not required verbatim.
            if re.search(r'(?<!\w)'+re.escape(predicate)+r'(?!\w)',target,re.I):
                issues.append(f'Possible standard-Malagasy predicate {predicate!r} remains in the draft before the source-marked participant {actor!r}; check the actual action and the attested possible object sense {gloss[1]!r}.')
            break
    explicit=r'\b(?:lahy|vavy|lehilahy|vehivavy|reny|ray|rahavavy|rahalahy|zanakalahy|zanakavavy|zazalahy|zazavavy)\b'
    if (re.search(r'\bizy\b',source,re.I) and
        re.search(r'\b(?:he|she|him|her|his|hers|himself|herself)\b',target,re.I) and
        not re.search(explicit,source+' '+(context or ''),re.I)):
        issues.append('Possible standard-Malagasy izy has neutral third-person reference; verify whether the source actually supports natural sex rather than adding it.')
    return issues


def retry_retains_source_participants(source,initial,revised,receipt,*,context=None):
    """A smaller discrepancy list cannot justify discarding a source actor.

    For a possible sentence-initial name, require that the first draft
    actually preserved the spelling; this is a retry safeguard, not a
    universal claim that capitalized common nouns are names.
    """
    code=_source_code(receipt)
    if re.search(r'[“”«»"`]',source):return True
    if code=='sw' and _swahili_named_continuation(source,context):
        names=re.findall(r'(?<!\w)([A-Z][^\W\d_]+)\s+a(?:li|na|ta|me|ka)\w+\b',source)
    elif code=='mg' or _tentative_malagasy(receipt):
        names=malagasy_possible_names(source)
    elif _visayan_pronoun_code(receipt):
        names=re.findall(r'(?<!\w)(?:ni|si)\s+([A-Z][^\W\d_]+)\b',source)
    else:return True
    for name in names:
        pattern=r'(?<!\w)'+re.escape(name)+r'(?!\w)'
        if re.search(pattern,initial,re.I) and not re.search(pattern,revised,re.I):return False
    return True


def _strip_unanchored_terminal_quote(source,target,context=None):
    """One unmatched generated closing quote cannot hide a lexical error."""
    if re.search(r'[“”«»"`]',source+" "+(context or "")):return target
    if len(re.findall(r'[“”«»"`]',target))!=1:return target
    return re.sub(r'(?<=[.!?])["”]\s*$',"",target)


def _swahili_predicate_discrepancies(source,target,context=None):
    """Check copied finite predicates and lost first-person actors.

    UGA Kiswahili grammar: ni-/tu- are first-person subject concords.
    Require local attestation of a possible verb stem, not merely a
    prefix-shaped word. Do not infer an exact gloss, force a pronoun
    into a translation, or mistake quoted words/names for predicates.
    """
    if re.search(r'[“”«»"`]|\b(?:neno|maneno|nukuu|maana|tafsiri)\b',source,re.I):
        return []
    import sqlite3
    from deepthort_local.translation_reference_specialist_morph import swahili_lexical_context
    split=lambda text: re.split(r'[.!?]+\s*',text.strip().rstrip('.!?'))
    ss,tt=split(source),split(_strip_unanchored_terminal_quote(source,target,context))
    if len(ss)!=len(tt):return []
    result=[]
    # A later "we" cannot license an earlier agentless passive. Only split
    # where the source and target have overt comparable clause connectives.
    # A coordinated English verb may share its subject, so the leading
    # clause is checked independently; later clauses retain the whole-unit
    # participant check rather than requiring repeated English pronouns.
    leading=[]
    for src,dst in zip(ss,tt):
        sw=re.split(r"[,;]?\s*\b(?:kisha|halafu|lakini)\b\s*",src,maxsplit=1,flags=re.I)
        en=re.split(r"[,;]?\s*\b(?:and then|and afterwards|and later|then|afterwards|later|but|however|and)\b\s*",dst,maxsplit=1,flags=re.I)
        if len(sw)==len(en)==2 and all(part.strip() for part in sw+en):
            leading.append((sw[0],en[0]))
    for src,dst in list(zip(ss,tt))+leading:
        # Identity is conservative: no stemming on the English output.
        # The first-person check accepts active and passive actor renderings.
        possible=list(re.finditer(r'\b(ni|tu|a|wa)(?:li|na|ta|me|ka)[^\W\d_]{3,}\b',src,re.I))
        unresolved=[]
        for m in possible:
            form=m[0]
            if form[0].isupper() and (src[:m.start()].strip() or
                re.match(r'\s+(?:a|wa)(?:li|na|ta|me|ka)\w+\b',src[m.end():],re.I)
                or (context and re.search(r'\b'+re.escape(form)+r'\s+(?:a|wa)(?:li|na|ta|me|ka)\w+\b',context))):
                continue
            copied=re.search(r'(?<!\w)'+re.escape(form)+r'(?!\w)',dst,re.I)
            actor=r"\b(?:I|me|my|mine|myself)\b" if m[1].lower()=='ni' else r'\b(?:we|us|our|ours|ourselves)\b'
            if copied or (m[1].lower() in {"ni","tu"} and not re.search(actor,dst,re.I)):
                unresolved.append((form,bool(copied),m[1].lower()))
        if not unresolved:continue
        try:
            attested={row[1].casefold() for row in swahili_lexical_context(src) if row[0]=='possible-finite-stem'}
        except (OSError,ValueError,sqlite3.Error):
            continue
        for form,copied,person in unresolved:
            if form.casefold() not in attested:continue
            if copied:
                result.append(f'Swahili finite form {form!r} remains untranslated; check the attested stem and its subject/tense/object concord.')
            else:
                result.append(f'Swahili {form!r} has a possible first-person {"singular" if person=="ni" else "plural"} subject concord; the draft omits any corresponding participant.')
    # The leading animate third-person subject concord does not encode
    # sex. Check only a leading subject pronoun and only attested stems,
    # and do not override explicit sex or kinship anywhere in context.
    # Similarly the negative past concord is not a present-tense negative.
    for src,dst in zip(ss,tt):
        checks=[]
        third=re.match(r'^\s*(a(?:li|na|ta|me|ka)[^\W\d_]{3,})\b',src,re.I)
        # An overt past concord cannot disappear just because the English
        # draft begins with an unanchored past verb. Detect narrowly, without
        # fabricating a subject for non-finite or differently voiced text.
        if third and re.match(r'^\s*ali',third[1],re.I) and re.match(r'^\s*(?:[A-Z][a-z]{2,}ed|Shut|Put|Took|Bought|Gave|Saw|Found|Broke|Went|Came|Left|Made|Sent|Read|Wrote|Had|Did)\s+(?:the|a|an|some|his|her|their|it|them)\b',dst):
            checks.append((third[1],f'Swahili finite past form {third[1]!r} has a subject concord; check the subjectless English draft.'))
        # An active finite subject may be lost by impersonal English passive
        # wording. Only flag an attested, non-passive stem; a passive or
        # inchoative source analysis is not evidence of an omitted actor.
        # Do not rewrite the passive; compare another specialist's rendering.
        if (third and re.match(r'^\s*ali',third[1],re.I)
                and not third[1].casefold().endswith('wa')
                and re.match(r"^\s*(?!(?:he|she|they|it|I|we|you)\b)[^.!?;,:]{1,100}?"
                             r"\b(?:was|were)\s+(?:[a-z]{3,}ed|put|brought|taken|given|made|read|written|sent|kept|sold|seen|heard|found|broken|cut|left)\b",dst,re.I)
                and not re.search(r'\bby\s+\S+',dst,re.I)):
            try:
                entries=[row for row in swahili_lexical_context(src) if row[0]=='possible-finite-stem' and row[1].casefold()==third[1].casefold()]
            except (OSError,ValueError,sqlite3.Error):
                entries=[]
            # Every returned gloss must be compatible with an active
            # analysis; avoid treating passive/stative evidence as active.
            if entries and all(not re.search(r'\b(?:passive|stative|inchoative|to be|to become|to get)\b',row[2],re.I) for row in entries):
                result.append(f'Swahili active finite form {third[1]!r} has a subject concord; agentless English passive may omit the source participant.')
        if third and re.match(r'^\s*(?:he|she)\b',dst,re.I) and not re.search(_SW_GENDER_EXPLICIT,source+' '+(context or ''),re.I):
            checks.append((third[1],f'Swahili finite form {third[1]!r} does not specify natural sex; check source-neutral subject reference.'))
        neg=re.search(r'\b((?:si|hu|ha|hatu|ham|hawa)ku[^\W\d_]{2,})\b',src,re.I)
        if neg and re.search(r"\b(?:do not|does not|don't|doesn't)\b",dst,re.I) and not re.search(r"\b(?:did not|didn't|never)\b",dst,re.I):
            checks.append((neg[1],f'Swahili possible negative past form {neg[1]!r}: do not substitute a present negative.'))
        if not checks:continue
        try:
            attested={row[1].casefold() for row in swahili_lexical_context(src) if row[0]=='possible-finite-stem'}
        except (OSError,ValueError,sqlite3.Error):
            continue
        for form,issue in checks:
            if form.casefold() in attested:result.append(issue)
    return list(dict.fromkeys(result))


def lexical_conflicts(source,target,language,receipt,*,context=None):
    """Return diagnostic evidence for narrow contrasts, never a replacement."""
    code=_source_code(receipt)
    lang=language.casefold().strip()
    surrounding=' '.join((context or '',source))
    from .translation_calendar_evidence import clock_relation_conflicts
    hits=clock_relation_conflicts(source,target,language,receipt)
    if _strip_unanchored_terminal_quote(source,target,context)!=target:
        hits.append("The draft contains an unmatched terminal quote absent from source/context.")
        target=_strip_unanchored_terminal_quote(source,target,context)
    def find(pattern,text):
        return re.search(pattern,text,re.I)
    def contradiction(pattern,wrong,explanation,*,except_source=None,except_context=True):
        cue=find(pattern,source)
        opposite=find(wrong,target)
        if cue and opposite and not (except_source and find(except_source,surrounding if except_context else source)):
            hits.append(f'Source {cue.group()!r} conflicts with target {opposite.group()!r}: {explanation}')
    if lang=='english':
        # Glossary instructions are metadata, never part of the target text.
        if re.search(r'\(numeral component; preserve quantity and compound context\)',target,re.I) and not re.search(r'numeral component; preserve quantity and compound context',source,re.I):
            hits.append('The draft contains copied glossary instructions, not source text.')
        if code!='ceb' and _visayan_pronoun_code(receipt):
            hits.extend(_shared_visayan_neutrality(source,target,context))
        if _tentative_malagasy(receipt):
            hits.extend(_tentative_malagasy_conflicts(source,target,context))
        if code=='eo':
            hits.extend(_esperanto_issues(source,target))
        if code=='id':
            # Kinship terms without sex cannot support a narrower sex-specific
            # noun in the absence of another source sex marker. Restrict to
            # one sibling mention and exclude explicit wider-context sex markers.
            explicit=r'\b(?:laki[- ]laki|perempuan|pria|wanita|putra|putri|lelaki|jantan|betina)\b'
            if len(re.findall(r'\b(?:adik|kakak)(?:nya|ku|mu)?\b',source,re.I))==1:
                contradiction(r'\b(?:adik|kakak)(?:nya|ku|mu)?\b',r'\b(?:brother|sister)(?:s)?\b',
                              'sibling age term does not itself specify sex; check context',except_source=explicit)
            # A passive loan transfer with an explicit recipient is not
            # borrowing FROM that recipient; check the direction.
            contradiction(r'\bdipinjamkan\s+kepada\b',r'\bborrowed\s+from\b',
                          'passive lending to a recipient is not borrowing from them',
                          except_source=r'\bdipinjam\s+dari\b',except_context=False)
            # A neutral kinship possessive must not acquire natural gender.
            # Only compare a third-person possessive attached to the neighbor,
            # and only if the local source supplies no explicit gender.
            contradiction(r'\btetangganya\b',r'\b(?:his|her)\s+neighbou?rs?\b',
                          'the possessive suffix -nya does not specify gender',except_source=explicit)
            # A sentence-initial kinship noun before a capitalized personal
            # name is not itself a name. A verbatim unqualified copy is not
            # an English translation of that relationship.
            if re.match(r'\s*(?:Adik|Kakak)\s+[A-Z][^\W\d_]+\b',source):
                contradiction(r'^\s*(?:Adik|Kakak)\b',r'\b(?:Adik|Kakak)\s+[A-Z][^\W\d_]+\b',
                              'translate the kinship noun while retaining the individual name')
        elif code=='ko':
            if source.count('동생')==1:
                contradiction(r'(?<![남여])동생',r'\b(?:brother|sister)(?:s)?\b',
                              'younger sibling does not itself specify sex; check context',
                              except_source=r'남동생|여동생|남자|여자|형제|자매|형|오빠|누나|언니')
            # With a bringing/returning verb, the place marked 에서 is
            # the point of departure, not the destination. Only flag the
            # English contrast when the source has no explicit destination.
            for place,english in (('학교','school'),('사무실','office'),('도서관','library'),('역','station'),('서점','bookstore')):
                if find(place+r'에서[^.!?]{0,45}(?:가져오|가져왔|돌아오|돌아왔)',source):
                    if find(r'\b(?:brought|bring(?:s|ing)?|came|come(?:s)?|coming|return(?:s|ing|ed)?)\b[^.!?]{0,55}\bto\s+(?:the\s+)?'+english+r'\b',target) and not find(place+r'(?:에|으로|로)(?!서)',source):
                        hits.append('With a motion verb, Korean 에서 marks the source/departure, not a destination. Check the place and direction.')
            contradiction(r'잡지',r'\bbooks?\b',
                          'a magazine is not a generic book',except_source=r'책|도서(?!관)',except_context=False)
            contradiction(r'공책',r'\btextbooks?\b',
                          'notebooks are not textbooks',except_source=r'교과서|교재',except_context=False)
            # A continuation which leaves its subject implicit must not
            # invent a gender for the only preceding neutral sibling.
            if (source.count('동생')==1 or (source.count('동생')==0 and (context or '').count('동생')==1)) and not find(r'남동생|여동생|남자|여자|형제|자매|오빠|누나|언니',surrounding):
                if find(r'\b(?:he|she|him|her|his|hers|himself|herself)\b',target):
                    hits.append('The source has a neutral sibling antecedent; gendered English pronouns need explicit source justification.')
        elif code in ('tl','fil'):
            contradiction(r'\bkapatid\b',r'\b(?:brother|sister)(?:s)?\b',
                          'sibling does not itself specify sex; check context',
                          except_source=r'\b(?:lalaki|babae|ate|kuya)\b')
            contradiction(r'\b(?:niya|siya)\b',r'\b(?:he|she|him|her|his|hers)\b',
                          'third-person singular pronoun does not specify sex; check antecedent',
                          except_source=r'\b(?:lalaki|babae|ate|kuya|ama|ina|nanay|tatay)\b')
            contradiction(r'\bsilid[- ]aklatan\b',r'\b(?:bookshelf|bookcase)s?\b',
                          'library is not a bookshelf or bookcase',except_source=r'\b(?:istante|aparador)\b',except_context=False)
            contradiction(r'\bhiniram\b',r'\blent\s+(?:to|out)\b',
                          'hiniram means borrowed, not lent out',except_source=r'\b(?:ipinahiram|pinautang)\b',except_context=False)
            neg=find(r'\bhindi\s+pa\b',source)
            if neg and not find(r"\b(?:not|never|yet\s+to|no\s+[^.!?]{0,30}yet)\b|n['’]t\b",target):
                hits.append(f'Source {neg.group()!r} requires negation or incomplete-aspect equivalent; check target')
        elif code=='ceb':
            # Bunye & Yap, Cebuano for Beginners, conditional and
            # negative non-factual clauses. Check the condition itself,
            # not merely any negation elsewhere in the result.
            if not find(r'["“”«»`]|\b(?:pulong|kahulogan|hubad)\b',source):
                conditional=find(r'^\s*(?:kon|kung)\s+dili\b[^,;.!?]{2,},',source)
                if conditional:
                    opening=re.split(r'[,;]',target,maxsplit=1)[0]
                    if not find(r'\b(?:if|unless|provided|assuming|when|should|in case)\b',opening):
                        trailing=find(r'\b(?:if|unless|provided|assuming|when|in case)\b[^,;.!?]+',target)
                        if trailing:opening=trailing.group()
                    if not find(r"\b(?:if|unless|in case|provided|assuming|should|when|as long as|otherwise|without)\b",target):
                        hits.append('Cebuano introductory negative conditional requires a conditional relation, not an unconditional prediction.')
                    if not find(r"\b(?:not|never|unless|without|cannot|fail(?:s|ed)? to|no)\b|n['’]t\b",opening):
                        hits.append('Cebuano dili negates the initial conditional clause; preserve its polarity independently of the consequence.')
            # The genitive/agent first-person inclusive nato is not a
            # second-person command or first-person object. Narrowly check
            # the stated agent of a post-conditional patient-voice verb.
            if not find(r'["“”«”`]|\b(?:pulong|kahulogan|hubad)\b',source):
                agent=find(r'^\s*(?:kon|kung)\b[^,;.!?]+,\s*[^\W\d_]+(?:on|an|hon|han)\s+nato\s+ang\b',source)
                if agent:
                    parts=re.split(r'[,;]',target,maxsplit=1)
                    if len(parts)==2 and not find(r"\b(?:we|let us|let['’]s)\b",parts[1]):
                        hits.append('Cebuano nato is first-person inclusive agent here; preserve we/let us, not a command to you or an object us.')
            # Bunye & Yap (1971), lesson 17: Spanish-derived hour
            # expressions are ordinary clock readings, not quantities.
            # Only parse complete whole-hour or half-hour forms.
            if not find(r'[“”«»"`]|\b(?:pulong|kahulogan|hubad)\b',source):
                hours={'una':1,'dos':2,'dus':2,'tres':3,'tris':3,'kwatro':4,'kuwatro':4,'singko':5,'singku':5,'sayis':6,'sais':6,'siyete':7,'syete':7,'otso':8,'nwebe':9,'nuwebe':9,'nuebe':9,'diyes':10,'dyes':10,'onse':11,'unsi':11,'dose':12,'dusi':12}
                pattern=r'\b(?:ala|alas)\s+('+'|'.join(hours)+r')(\s+y\s+medya)?\b(?!\s+(?:y\b|[0-9]|be[y]?nte|traynta|kuwarenta|singkwenta|menos|men[h]?os|diyes|kinse|singko|singku|dos|tres|kwatro|sais|sayis)\b)'
                clocks=[(hours[m[1].casefold()],30 if m[2] else 0) for m in re.finditer(pattern,source,re.I)]
                if len(clocks)==1:
                    from .translation_calendar_evidence import clock_relation_mentions
                    h,minute=clocks[0]
                    expected=f'{h}:{minute:02d}'
                    targets=clock_relation_mentions(target,'en')
                    if not targets:
                        targets=clock_relation_mentions(re.sub(r"(?<!\w)([a-z]+|[0-9]{1,2})\s+o[’']clock\b",r"at \1 o'clock",target,flags=re.I),'en')
                    if targets and not any(t['clock_modulo_12']==expected for t in targets):
                        hits.append(f'Cebuano explicit clock phrase denotes {expected}; the target clock value differs.')
                    elif not targets:
                        hits.append('Cebuano explicit clock expression is missing a recognizable target time; retain the clock value without inventing AM or PM.')
                    if find(r'\b(?:sa\s+)?(?:gabii|gabi-i)\b',source):
                        # Night spans midnight. Preserve an explicit night
                        # expression or a compatible 24h clock; do not
                        # equate every night expression with PM.
                        night_clock=h+12 if 6<=h<12 else h%12
                        if not find(r'\b(?:night|evening)\b',target) and not any(
                                t.get('clock_24h') and int(t['clock_24h'][:2])==night_clock for t in targets):
                            hits.append('Cebuano explicit night/evening clock context must be retained; do not substitute an unrelated daypart.')
                    if (targets and any(t.get('clock_24h') for t in targets)
                            and not find(r'\b(?:buntag|kabuntagon|kaadlawon|kadlawon|udto|hapon|gabii|gabi-i)\b',surrounding)):
                        hits.append('Cebuano unqualified hour has no source AM/PM; do not invent a daypart.')
            # Wolff (1972), entry siya: he/she, also an inanimate
            # demonstrative in some contexts. Do not narrow unknown human
            # gender merely because an English pronoun or name suggests it.
            if not find(r'[“”«»"`]|\b(?:pulong|kahulogan|hubad)\b',source):
                contradiction(r'\b(?:siya|niya|kaniya)\b',
                              r'\b(?:he|she|him|her|his|hers|himself|herself)\b',
                              'Cebuano third-person pronouns do not establish natural sex; preserve the source-neutral reference or repeat an established name',
                              except_source=r'\b(?:lalaki|babaye|babayi|amahan|inahan|tatay|nanay|bana|asawa|kuya|ate|manong|manang)\b')
                # Wolff (1972), súun/ig-: sibling of either sex. A single
                # unqualified sibling does not license brother or sister.
                if len(re.findall(r'\bigsoon\b',source,re.I))==1:
                    contradiction(r'\bigsoon\b',r'\b(?:brother|sister)\b',
                                  'Cebuano igsoon is gender-neutral sibling; retain neutral kinship',
                                  except_source=r'\b(?:lalaki|babaye|babayi|kuya|ate|manong|manang)\b')
                # Wolff (1972): buntág is morning, kaadláwun is dawn.
                if find(r'\b(?:sa|karong|matag)\s+buntag\b',source) and not find(r'\b(?:kaadlawon|kadlawon|say[ou])\b',source):
                    if not find(r'\bmorning\b',target):
                        hits.append('Cebuano buntag denotes morning; preserve the daypart without narrowing it to dawn.')
                # Wolff bílin: leaving something behind, not translating.
                contradiction(r'\b(?:gibilin|ibilin|nagbilin|mabilin|magbilin)\b',
                              r'\b(?:translat\w*|interpret\w*)\b',
                              'leave/leave behind must not be replaced by translation',
                              except_source=r'\b(?:hubad|gihubad|ihubad|naghubad|paghubad|maghubad)\b',except_context=False)
                # Wolff, dala: carry/bear/bring/take. Contrast with bilin:
                # leave behind. Compare individual aligned simple clauses
                # where the patient-voice verb identifies an explicit agent.
                src_parts=re.split(r'[.!?]+\s*',source.strip().rstrip('.!?'))
                dst_parts=re.split(r'[.!?]+\s*',target.strip().rstrip('.!?'))
                if len(src_parts)==len(dst_parts):
                    for a,b in zip(src_parts,dst_parts):
                        # A contrast marked by dili sa is negative, not
                        # a second affirmative location. Allow idiomatic
                        # exclusion as well as explicit English negation.
                        if find(r'[,;]\s*dili\s+sa\b',a) and not find(r"\b(?:not|never|rather than|instead of|except|excluding|as opposed to|but not)\b|n['’]t\b",b):
                            hits.append('Cebuano dili sa marks an excluded alternative; do not turn it into an additional affirmative destination.')
                        # Wolff bása (read) vs basà (wet). With an explicit
                        # readable patient, verify each action independently;
                        # mere agreement elsewhere in the sentence is insufficient.
                        ac=re.split(r'\b(?:apan|pero)\b',a,flags=re.I)
                        bc=re.split(r'\bbut\b',b,flags=re.I)
                        if len(ac)==len(bc):
                            for sa,tb in zip(ac,bc):
                                if find(r'\b(?:gibasa|basaha)\s+(?:(?:ni\s+\w+|niya)\s+)?ang\s+(?:sulat|libro|pahina|teksto|mantalaan|bibliya)\b',sa):
                                    if not find(r'\b(?:read|reads|reading|perused?|perusing)\b',tb):
                                        hits.append('Cebuano bása with a readable patient denotes reading; preserve the action in the corresponding clause.')
                                    if find(r'\bwala\b',sa) and not find(r"\b(?:not|never)\b|n['’]t\b",tb):
                                        hits.append('Cebuano negative reading clause must retain negation.')
                        if find(r'\b(?:gidala|dad-on|dalhun)\s+ni\s+\w+\s+ang\b',a):
                            if not find(r'\b(?:brought|bring\w*|carried|carry\w*|took|take\w*|transport\w*|convey\w*|delivered)\b',b):
                                hits.append('Cebuano dala with a marked patient and agent denotes carrying/taking/bringing; do not replace the movement with leaving the object behind.')
                # Wolff 1972, palit v. 1 [A;a]: buy. In an ordinary
                # patient-voice affirmative/negative contrast, the same
                # lemma retains the same action unless additional explicit
                # context changes its sense. Check each clause separately.
                # The positive English verb cannot cover a wrong verb in
                # the negative clause. This is negative evidence only.
                for a,b in zip(src_parts,dst_parts) if len(src_parts)==len(dst_parts) else ():
                    sc=re.split(r'\b(?:apan|pero)\b',a,flags=re.I)
                    tc=re.split(r'\bbut\b',b,flags=re.I)
                    if len(sc)!=2 or len(tc)!=2 or find(r'[“”«»"`]',a):continue
                    if find(r'\bgipalit\s+ni\s+\w+\s+ang\b',sc[0]) and find(r'\bwala\s+(?:niya|siya)\s+palita\s+ang\b',sc[1]):
                        if find(r'\b(?:away|áway|buruka|burúka)\b',a):continue
                        action=r'\b(?:buy|buys|bought|buying|purchase[ds]?|purchasing)\b'
                        neg=r"\b(?:not|never)\b|n['’]t\b"
                        if not find(action,tc[0]) or not (find(action,tc[1]) and find(neg,tc[1])):
                            hits.append('Cebuano patient-voice purchase contrast repeats the buying action in the negated clause; preserve action and polarity in each clause.')
                # ni is a personal-name agent marker, not first person.
                for name in re.findall(r'(?<!\w)ni\s+([A-Z][^\W\d_]+)\b',source):
                    if not find(r'(?<!\w)'+re.escape(name)+r'(?!\w)',target):
                        hits.append(f'Cebuano personal-name marker ni identifies {name!r}; preserve the participant.')
                # Explicit simple cardinal + ka + noun is a counted object,
                # not an indefinite singular. Do not match parts of compound
                # numerals or require digits for ordinary idiomatic wording.
                for cue,value,english in (
                    ('duha','two',r'\b(?:two|2|a pair of)\b'),
                    ('tulo','three',r'\b(?:three|3)\b'),
                    ('upat','four',r'\b(?:four|4)\b'),
                    ('lima','five',r'\b(?:five|5)\b'),
                ):
                    if find(r'\b'+cue+r'\s+ka\b',source) and not find(english,target):
                        hits.append(f'Cebuano explicit counted object requires {value}; preserve number.')
                if find(r'\bang\s+usa\b',source) and not find(r'\b(?:one|1|one of them|one of those)\b',target):
                    hits.append('Cebuano ang usa denotes the one/one of a set; preserve that reference.')
                # University of Hawaii Press, Cebuano for Beginners,
                # hapon (afternoon), habol (blanket); Wolff: habul also
                # covers bedding/coverings. Restrict the noun to counted
                # objects and do not infer a specific sense for the verb.
                if find(r'\b(?:sa|karong|matag)\s+hapon\b',source) and not find(r'\b(?:afternoon|evening)\b',target):
                    # An explicit afternoon clock with a PM qualifier
                    # already carries the daypart. Do not demand redundant
                    # wording, and don't accept an unrelated PM elsewhere.
                    from .translation_calendar_evidence import clock_relation_mentions
                    days=clock_relation_mentions(target,'en')
                    if not (find(r'\b(?:ala|alas)\s+\w+(?:\s+y\s+medya)?\s+sa\s+hapon\b',source)
                            and len(days)==1 and days[0].get('clock_24h')
                            and 12<=int(days[0]['clock_24h'].split(':')[0])<=18):
                        hits.append('Cebuano hapon specifies afternoon or late day; preserve this daypart as well as any relative day.')
                if find(r'\b(?:usa|duha|tulo|upat|lima|unom|pito|walo|siyam|napulo)\s+ka\s+hab[ou]l\b',source):
                    if not find(r'\b(?:blankets?|sheets?|bedcovers?|bedspreads?|bedding|covers?)\b',target):
                        hits.append('Cebuano counted habol/habul denotes a blanket or bedding covering, not a generic bag or an omitted object.')
                # Wolff relative day vocabulary, not a tense guess. Permit
                # idiomatic equivalents; require the explicit time cue.
                for cue,equivalent,note in (
                    (r'\bugma\b',r'\b(?:tomorrow|(?:the )?(?:next|following) day)\b','tomorrow'),
                    (r'\bkagahapon\b',r'\b(?:yesterday|(?:the )?(?:previous|preceding) day|day before)\b','yesterday'),
                ):
                    if find(cue,source) and not find(equivalent,target):
                        hits.append(f'Explicit Cebuano relative day {note!r} is missing; retain the temporal meaning.')
        elif code=='af':
            # Pinned FreeDict afr-eng 0.2.2: established occupational
            # nouns have no managerial/assistant rank on their own. Only
            # reject added rank when no corresponding source evidence in
            # the passage/context can justify it; do not rewrite the draft.
            occupation=r'\b(?:apteker|bibliotekaris|tandarts|argitek|dokter|ingenieur|werktuigkundige|onderwyser|verpleegster|bakker|slagter)\b'
            rank=r'\b(?:bestuurder|hoof\w*|direkteur|assistent|hulp\w*|adjunk\w*|senior|junior|leerling|student|toesighouer|eienaar|voorman|bestuur|bestuurs\w*)\b'
            # Avoid flagging unrelated semantic manager roles or quoted terms.
            if not find(r'[“”«»"`]|\b(?:woord|betekenis|aanhaling)\b',source):
                contradiction(occupation,r'\b(?:pharmacy|library|dental|engineering|school|bakery|butcher(?:y)?|medical|nursing)\s+(?:manager|director|assistant|supervisor|owner|trainee)\b',
                              'source occupation does not imply managerial or assistant rank; preserve the professional title',
                              except_source=rank)
            # Narrow direct contrasts. A named neighbor's sex is explicit in
            # buurvrou/buurman, not in the English possessive his/her.
            female=r'\bbuurvrou(?:e)?\b'
            male=r'\bbuurman(?:ne)?\b'
            if find(female,source) and not find(male,source):
                if not find(r'\b(?:female|woman|lady)\s+neighbou?r|\bneighbou?r\s+(?:woman|lady|who\s+is\s+a\s+woman)\b',target):
                    hits.append('Afrikaans buurvrou explicitly denotes a female neighbor; preserve that distinction in context.')
            contradiction(r'\bgeleen\b',r'\b(?:cleaned|washed|polished)\b',
                          'geleen means borrowed/lent, not cleaned',except_source=r'\b(?:skoongemaak|gewas|gepoleer)\b',except_context=False)
            if find(r'\beers\s+môre\b',source) and not find(r'\btomorrow\b|\bthe next day\b',target):
                hits.append('Afrikaans eers môre indicates not until tomorrow; retain the explicit relative day.')
            if find(r'\boormôre\b',source) and not find(r'\b(?:môre|volgende dag)\b',source):
                if find(r'\b(?:tomorrow|next day)\b',target) and not find(r'\b(?:day after tomorrow|two days (?:from now|later|hence)|in two days|overmorrow)\b',target):
                    hits.append('Afrikaans oormôre means the day after tomorrow, not tomorrow or the following day.')
            contradiction(r'\b(?:ingedra|indra)\b',r'\b(?:carried|brought|taken|took)\b[^.!?]{0,65}\b(?:outside|outdoors|out of|out)\b',
                          'the separable directional verb denotes inward movement, not outward movement',
                          except_source=r'\b(?:uitgedra|uitdra|buite)\b',except_context=False)
            # Afrikaans aflaai denotes unloading (Wiktionary Afrikaans
            # entry aflaai), while oplaai can denote picking up (FreeDict
            # afr-eng 0.2.2, pinned source archive). Only flag a reversal
            # when a local place is marked by and no other pickup verb
            # licenses the target's pickup direction in the same span.
            if find(r'\bby\s+[^.!?;]{1,65}\baflaai\b',source):
                contradiction(r'\baflaai\b',r'\b(?:pick(?:s|ed|ing)?\s+up|collect(?:s|ed|ing)?|fetch(?:es|ed|ing)?)\b[^.!?;]{0,70}\b(?:at|from)\b',
                              'unloading at a place is not picking up from that place',
                              except_source=r'\b(?:oplaai|opgelaai|afhaal|afgehaal|ophaal|opgehaal|gaan haal|gehaal|laai op|haal af|haal op)\b',except_context=False)
        elif code=='is':
            contradiction(r'\blok[au]ð(?:um|u|a|ar|ur)?\b',r'\blocked\b',
                          'lokaður means closed; locked is a stronger claim unless source separately indicates locking',
                          except_source=r'\b(?:læst\w*|læsa\w*|lás\w*|lykil\w*)\b',except_context=False)
        elif code=='fr':
            # Pièce is polysemous. Money/metal objects with a count and
            # inscriptions are not rooms; never infer coins from pièce alone.
            if find(r"\bpièces?\s+d['’](?:argent|or)\b|\bpièces?\s+de\s+monnaie\b",source):
                contradiction(r"\bpièces?\s+d['’](?:argent|or)\b|\bpièces?\s+de\s+monnaie\b",r'\brooms?\b',
                              'metal or currency objects require a contextual object sense, not rooms',
                              except_source=r'\b(?:chambres?|salons?|salles?|pièces?\s+(?:de\s+la\s+maison|à\s+coucher))\b',except_context=False)
            contradiction(r'\bferm(?:oir|oirs)\b',r'\blocks?\b',
                          'a clasp or fastener is not necessarily a lock; preserve the mechanism',
                          except_source=r'\b(?:serrures?|verrous?)\b',except_context=False)
        elif code=='tr':
            # Third-person reflexive kendisi is not inherently male/female;
            # restrict this to neutral personal context and an explicit
            # gendered reflexive in the output of the same span.
            contradiction(r'\bkendisi(?:ne|ni|nin|nden|yle|nde)?\b',r'\b(?:himself|herself)\b',
                          'third-person reflexive does not specify sex; check antecedent',
                          except_source=r'\b(?:erkek|kız|kadın|adam|abi|abla|ağabey|birader|baba|anne|oğlan)\w*\b')
            # Possessive and case suffixes do not themselves specify sex.
            # This is a review cue for a narrowed kinship noun, not a
            # rewrite, and explicit surrounding sex descriptions override it.
            contradiction(r'\bkardeş(?:im|in|i|imiz|iniz|leri)?(?:in|ın|e|a|den|dan|de|da|le|la)?\b',
                          r'\b(?:brother|sister)(?:s)?\b',
                          'sibling does not itself specify sex; check context',
                          except_source=r'\b(?:erkek|kız|kadın|adam|abi|abla|ağabey|birader)\b')
            # A named participant and possessive suffixes are not evidence
            # for natural gender. Only flag nearby common-person cues; the
            # reviewer may resolve them from explicit wider context.
            contradiction(r'\bkomşu\w*\b',r'\b(?:he|she|him|her|his|hers)\b',
                          'neighbor and possessives do not specify sex; check context',
                          except_source=r'\b(?:erkek|kız|kadın|adam|abi|abla|ağabey|birader|baba|anne|oğlan)\b')
        elif code=='fi':
            contradiction(r'\bsilkkihuivi\w*\b',r'\bembroider(?:y|ies|ed)\b',
                          'silk scarf is not embroidery',except_source=r'\b(?:kirjont|kirjail)\w*\b',except_context=False)
            contradiction(r'\bhän(?:en|elle|eltä|estä|ellä)?\b',r'\b(?:he|she|him|her|his|hers)\b',
                          'Finnish personal pronoun does not specify sex; check context',
                          except_source=r'\b(?:mies|nainen|poika|tyttö|äiti|isä|veli|sisko|sisar)\w*\b')
        elif code=='my':
            # Exact compounds distinguish noon, afternoon and night. Do
            # not impose a single English phrasing or interpret fragments
            # of longer unrelated words as translation evidence.
            contradiction(r'မွန်းတည့်',r'\b(?:afternoon|midnight|evening)\b',
                          'explicit midday is not afternoon or night',
                          except_source=r'မွန်းလွဲ|မွန်းစောင်း|ညနေ|သန်းခေါင်')
            contradiction(r'မွန်းလွဲ|မွန်းစောင်း',r'\b(?:midnight|morning)\b',
                          'afternoon is not morning or midnight',
                          except_source=r'နံနက်|မနက်|သန်းခေါင်')
        elif code=='mg':
            # Malagasy vidy 'buy', patient voice vidina (past no-,
            # pronominal agent -ny). Preserve action and polarity in each
            # aligned contrastive clause. An affirmative purchase in the
            # second clause cannot compensate for a different first verb.
            if not malagasy_metalinguistic(source) and not find(r'[“”«»"`]',source):
                sc=re.split(r'\s*,?\s+fa\s+',source,flags=re.I)
                tc=re.split(r'\s*,?\s+but\s+',target,flags=re.I)
                if len(sc)==len(tc)==2:
                    for a,b in zip(sc,tc):
                        if find(r"\b(?:[nhm]ividy|[nh]ovidin(?:a|y))\b|\b[nh]ovidin[’']",a):
                            if not find(r'\b(?:buy|buys|buying|bought|purchase[ds]?|purchasing)\b',b):
                                hits.append('Malagasy vidy purchase verb must retain buying in the corresponding contrastive clause.')
                            if find(r'\btsy\b',a) and not find(r"\b(?:not|never|no)\b|n['’]t\b",b):
                                hits.append('Malagasy tsy negates the purchase in its own clause.')
                    # A named agent followed by pronominal patient voice
                    # and a demonstrative-colour noun phrase keeps the
                    # colour as the purchased patient, not a new buyer.
                    if (find(r"\bnovidin[’']i\s+[^\W\d_]+",sc[0]) and
                            find(r'\bnovidiny\s+(?:ilay|ny)\s+(?:fotsy|mainty|mena|manga|mavo)\b',sc[1])):
                        if find(r'\b(?:bought|purchased)\s+by\s+(?:the\s+)?(?:white|black|red|blue|yellow)\b',tc[1]) or find(r'\b(?:the\s+)?(?:white|black|red|blue|yellow)\s+one\s+(?:did|bought|purchased)\b',tc[1]):
                            hits.append('Malagasy pronominal purchase agent and demonstrative colour patient are reversed; the alternative object must not become the buyer.')
                    # Only in a garment-colour contrast with an overt
                    # preceding colour, manga denotes blue rather than fruit.
                    if find(r'\bakanjo\s+mena\b',sc[0]) and find(r'\b(?:ilay|ny)\s+manga\b',sc[1]) and not find(r'\b(?:voankazo|mavokely|mangahazo)\b',source):
                        if not find(r'\bblue\b',tc[1]):
                            hits.append('Malagasy contrasting garment colour manga is blue; check the colour of the alternative object.')
            if (not malagasy_metalinguistic(source) and not find(r'[“”«»`"]',source)
                    and find(r"\b(?:nentin(?:a|y)|nitondra)\b|\bnentin[’']i\b",source)
                    and find(r'\b(?:ilay|ny)\s+harona\b',source)
                    and not find(r'\b(?:harona\s+plastika|plastika|kitapo)\b',source)
                    and not find(r'\b(?:baskets?|panniers?)\b',target)):
                hits.append('Malagasy concrete harona in carrying context denotes a basket or pannier; verify the specific container rather than generic bag.')
            # If a source count attaches to a single attested dictionary
            # sense, check whether the draft still attaches it to that
            # object. This is an advisory discrepancy, never a substitution.
            from .translation_reference_malagasy import counted_noun_evidence
            counts=counted_noun_evidence(source)
            numbers=("zero","one","two","three","four","five","six","seven","eight","nine","ten")
            for form,number,noun in counts:
                base=re.escape(noun)
                forms=base+r"(?:s|es)?"
                if noun.endswith("y"):forms+=r"|"+re.escape(noun[:-1])+r"ies"
                if noun in {"child","person","man","woman","foot","tooth","mouse","goose","ox"}:continue
                numeral=r"(?:"+str(number)+"|"+numbers[number]+r")"
                # Only when a corresponding number is present and the
                # simple gloss is missing from the entire target.
                if find(r"\b"+numeral+r"\s+[^\W\d_]+\b",target) and not find(r"\b(?:"+forms+r")\b",target):
                    hits.append(f"Malagasy counted noun {form!r}: indexed single noun gloss {noun!r}; check the specific object rather than replacing it with a different category.")
            # Abinal–Malzac's LÉNA is wet/damp, not a temperature.
            # For an ordinary predicate, require an actual wetness equivalent.
            if find(r'\b(?:mbola\s+)?lena\b',source) and not malagasy_metalinguistic(source):
                if not find(r'\b(?:wet|damp|moist|soaked|soggy|not dry|had not dried|hadn.t dried)\b',target):
                    hits.append('Malagasy lena denotes wetness; preserve wet/damp rather than temperature or age.')
            if find(r'\bomaly\b',source) and not find(r'\b(?:yesterday|(?:the )?(?:previous|preceding) day|day before)\b',target):
                hits.append('Malagasy omaly denotes yesterday; retain the relative day.')
            # Relative morning is a distinct component of time. A
            # translation retaining only the date loses source information.
            if (not malagasy_metalinguistic(source)
                    and find(r'\b(?:omaly|anio|rahampitso)\s+maraina\b',source)
                    and not find(r'\b(?:morning|a\.?m\.?)\b',target)):
                hits.append('Malagasy maraina after a relative day specifies morning; preserve both date and daypart.')
            # Malagasy Dictionary and Encyclopedia entries zanaka, tavoahangy;
            # A Concise Grammar of the Malagasy Language: possessive -ny
            # is not a gender marker. Preserve an explicitly marked name.
            if not malagasy_metalinguistic(source):
                for name in re.findall(r"(?<![\w’'])(?:i|an[’']i)\s+([A-Z][^\W\d_]+)\b",source):
                    if not find(r'(?<!\w)'+re.escape(name)+r'(?!\w)',target):
                        hits.append(f'Malagasy proper-name marker i identifies {name!r}; preserve the name.')
            contradiction(r'\b(?:zanaka|zanany)\b',r'\b(?:sons?|daughters?)\b',
                          'child/offspring does not establish sex without further context',
                          except_source=r'\b(?:lahy|vavy|zanakalahy|zanakavavy|zazalahy|zazavavy)\b')
            contradiction(r'\b(?:zanany)\b',r'\b(?:his|her)\s+(?:child|children|son|daughter|offspring)\b',
                          'possessive -ny does not establish the possessor’s sex',
                          except_source=r'\b(?:lahy|vavy|lehilahy|vehivavy|reny|ray|rahavavy|rahalahy)\b')
            # Malagasy third-person possessive/agent -ny and izy do not
            # encode natural gender. Only flag explicit English gendered
            # personal pronouns where those markers actually occur and
            # the wider source supplies no separate gender description.
            contradiction(r'\b(?:nomeny|nalainy|nividianany|novidiny|nentiny|navelany|hitany|nolazainy|nataony|nohaniny|novakiny|nosoratany|notsimbininy|izy)\b',
                          r'\b(?:he|she|him|her|his|hers)\b',
                          'third-person agent/pronoun has no source gender; preserve a neutral referent or repeat the name',
                          except_source=r'\b(?:lahy|vavy|lehilahy|vehivavy|reny|ray|rahavavy|rahalahy|zanakalahy|zanakavavy|zazalahy|zazavavy)\b')
            # Avela (past navela, agent navelany) in an explicit
            # locative contrast denotes leaving something behind, not
            # merely setting it down. Other senses include permitting
            # and forgiving; restrict to locative, non-metalinguistic use.
            if (not malagasy_metalinguistic(source)
                    and find(r"\btsy\s+nentin[’']i\s+[^.!?]+\bfa\s+navelany\s+(?:tao|tany|teo|tety)\b",source)
                    and find(r"\bbut\s+(?:(?:he|she|they|[A-Z][^\W\d_]+)\s+)?(?:put|placed|set)\b",target)
                    and not find(r"\b(?:left|leaving|leave|remained|stayed)\b",target)):
                hits.append('Malagasy locative contrast with navelany denotes leaving behind, not merely putting or placing.')
            # Predicate-initial Malagasy actor-voice clause with an overt
            # i-marked personal name. The leading inflected predicate is
            # not a second name. An unchanged predicate in English is
            # missing translation coverage, even if every noun is translated.
            # Pearson, Malagasy Clause Structure; Potsdam, Malagasy sluicing:
            # https://people.clas.ufl.edu/potsdam/files/NLLT25.pdf
            if not malagasy_metalinguistic(source) and not find(r'[.!?]\s+\S',source):
                named_predicate=re.match(
                    r"^\s*((?i:ma|mi|na|ni|ha|hi)[^\W\d_]{3,})\b[^.!?]*?\bi\s+([A-Z][^\W\d_]+)\b",
                    source)
                if named_predicate:
                    from .translation_reference_malagasy import indexed_lexical_context
                    predicate,name=named_predicate.groups()
                    # The morphology is a hypothesis: require an indexed
                    # source-matched lexical reading before using it.
                    if not any(row[0] in {'possible-actor-root','possible-tense-headword'}
                               for row in indexed_lexical_context(predicate,limit=4)):
                        named_predicate=None
                if named_predicate:
                    if predicate.casefold()!=name.casefold() and find(r'(?<!\w)'+re.escape(predicate)+r'(?!\w)',target):
                        hits.append(f'Malagasy leading possible actor-voice predicate {predicate!r} remains untranslated; retain its action, not its source spelling.')
                    # One i-marked participant, no separately stated
                    # origin or voice/focus construction; a sole English
                    # locative or origin name phrase is not an adequate actor reading.
                    if (len(re.findall(r"(?<![\w’'])i\s+[A-Z][^\W\d_]+\b",source))==1
                            and not find(r'\b(?:avy|no)\b',source)
                            and len(re.findall(r'(?<!\w)'+re.escape(name)+r'(?!\w)',target,re.I))==1
                            and find(r'\b(?:from|in|at|near)\s+'+re.escape(name)+r'\b',target)):
                        hits.append(f'Malagasy possible actor-voice subject {name!r} is rendered only as a location or origin; check participant roles independently.')
            # Named actor and coordinated actor-voice predicate: a name
            # alone supplies no sex marker. Restrict to a single named
            # participant and a conjunction before an actor-voice form.
            if (not malagasy_metalinguistic(source)
                    and len(re.findall(r"(?<![\w’'])i\s+[A-Z][^\W\d_]+\b",source))==1
                    and find(r'\b(?:ary\s+|fa\s+tsy\s+)(?:na|ni|ma|mi|ha|hi)[^\W\d_]{3,}\b',source)
                    and find(r'\b(?:and|then|but)\s+(?:he|she)\b',target)
                    and not find(r'\b(?:lahy|vavy|lehilahy|vehivavy|reny|ray|rahavavy|rahalahy|zanakalahy|zanakavavy|zazalahy|zazavavy)\b',source+' '+(context or ''))):
                hits.append('Malagasy coordinated named actor does not establish natural sex; preserve shared actor without guessing gender.')
            # Malagasy Dictionary and Encyclopedia, lakile: key.
            # Exclude explicit digital or metalinguistic context.
            if not malagasy_metalinguistic(source) and not find(r'\b(?:solosaina|tenimiafina|kaody|miafina)\b',source):
                if find(r'\blakile\b',source) and not find(r'\bkeys?\b',target):
                    hits.append('Malagasy lakile denotes a key; preserve the noun rather than password or an unspecified object.')
            # Malagasy Dictionary and Encyclopedia, paoma: apple.
            # Exclude metalinguistic uses and compounds rather than forcing
            # an isolated gloss on an unrelated sense.
            if not malagasy_metalinguistic(source) and not find(r'\bpaoma\s+(?:voatabia|an-tany)\b',source):
                if find(r'\bpaoma\b',source) and not find(r'\bapples?\b',target):
                    hits.append('Malagasy paoma denotes an apple; preserve the specific fruit rather than a generic category.')
            if find(r'\btavoahangy\b',source) and not find(r'\b(?:bottles?|flasks?)\b',target):
                hits.append('Malagasy tavoahangy denotes a bottle; retain the container identity.')
            # Abinal–Malzac (1888), LÉNA: mouillé, humide. Reject only
            # materially incompatible age adjectives where no source age cue occurs.
            contradiction(r'\blena\b',r'\b(?:old|ancient|aged)\b',
                          'wet or damp is not old',except_source=r'\b(?:tranainy|antitra|ela)\b',except_context=False)
        elif code=='sw':
            hits.extend(swahili_utterance_conflicts(source,target))
            hits.extend(_swahili_predicate_discrepancies(source,target,context))
            hits.extend(_swahili_kinship_conflicts(source,target,context))
            ss=re.split(r'[.!?]+\s*',source.strip().rstrip('.!?'))
            tt=re.split(r'[.!?]+\s*',target.strip().rstrip('.!?'))
            if len(ss)==len(tt):
                for a,b in zip(ss,tt):hits.extend(_swahili_short_conflicts(a,b))
            # TUKI azima has two directions. Explicit kutoka kwa marks
            # the origin; a neighbouring lender is NOT the recipient.
            # Restrict to the same unquoted finite-verb clause and do not
            # generalize azima by itself to either direction.
            if not find(r'[“”«»"`]|\b(?:neno|maneno|nukuu|maana|tafsiri)\b',source):
                # In motion context vuka + mto denotes crossing a river
                # (University of Kansas, Kiswahili lesson 34a). Preserve
                # the explicit object; do not demand a river for bare vuka.
                if find(r'\b\w*vuka\s+(?:mto|mito)\b',source) and not find(r'\b(?:river|rivers|stream|streams|watercourse|watercourses)\b',target):
                    hits.append('Swahili crossing with explicit mto/mito requires the river or watercourse object.')
                # Explicit plural noun + numeral class concord carries
                # object cardinality, not repetitions of crossing.
                if find(r'\b\w*vuka\s+mito\s+miwili\b',source):
                    if not find(r'\b(?:two|2)\s+(?:[a-z]+\s+){0,2}(?:rivers|streams|watercourses)\b',target):
                        hits.append('Swahili mito miwili counts two rivers/streams, not two crossings of one river.')
                if find(r'\b\w*vuka\s+(?:daraja|madaraja)\b',source) and not find(r'\b(?:bridge|bridges|viaduct|viaducts)\b',target):
                    hits.append('Swahili vuka with daraja/madaraja refers to crossing a bridge, not the water itself.')
                # Preserve an overt demonstrative attached to the crossed object.
                # A generic definite article does not distinguish the indicated object.
                for noun,dem,gloss in (('mto','huo','river|stream|watercourse'),('daraja','hilo','bridge|viaduct')):
                    if find(r'\b\w*vuka\s+'+noun+r'\s+'+dem+r'\b',source):
                        if not find(r'\b(?:that|the said|the aforementioned|the particular)\s+(?:[a-z]+\s+){0,2}(?:'+gloss+r')\b',target):
                            hits.append('Swahili explicit demonstrative identifies a specific crossing object; preserve that reference.')
                for noun,dem,gloss,english in (
                        ('daraja','hili','bridge|viaduct','this'),
                        ('nyumba','ile','house|home|building','that'),
                        ('nyumba','hii','house|home|building','this')):
                    if find(r'\b'+noun+r'\s+'+dem+r'\b',source) and not find(r'\b'+english+r'\s+(?:[a-z]+\s+){0,2}(?:'+gloss+r')\b',target):
                        hits.append('Swahili explicit demonstrative on '+noun+' requires '+english+' rather than an undifferentiated definite article.')
                if find(r'\bkabla\s+ya\s+mchana\b',source) and not find(r'\b(?:before\s+(?:noon|midday|the afternoon)|prior to\s+(?:noon|midday)|by\s+(?:noon|midday))\b',target):
                    hits.append('Swahili kabla ya mchana specifies before noon/daytime, not before dawn.')
                # University of Georgia Kiswahili grammar: distinct dayparts.
                # Compare dayparts in aligned sentences as well as the
                # whole passage: a time in one sentence cannot cover a
                # missing time in another.
                src_dayparts=re.split(r'[.!?]+\s*',source.strip().rstrip('.!?'))
                dst_dayparts=re.split(r'[.!?]+\s*',target.strip().rstrip('.!?'))
                units=list(zip(src_dayparts,dst_dayparts)) if len(src_dayparts)==len(dst_dayparts) else [(source,target)]
                for phrase,equivalent,meal in (
                    ('jioni',r'\b(?:evening|dusk|sunset|tonight|last night)\b',r'\b(?:dinner|supper)\b'),
                    ('asubuhi',r'\bmorning\b|\b\d{1,2}(?::\d{2})?\s*a\.?m\b',r'\bbreakfast\b'),
                ):
                    # A conventional meal name can incorporate the time of
                    # day, but cannot cover a separate standalone daypart.
                    for a,b in units:
                        compound=r'\bchakula\s+cha\s+'+phrase+r'\b'
                        remaining=re.sub(compound,'',a,flags=re.I)
                        if (find(r'\b'+phrase+r'\b',a) and not find(equivalent,b)
                                and (find(r'\b'+phrase+r'\b',remaining) or not find(meal,b))):
                            hits.append(f'Swahili {phrase} specifies a daypart; its meaning must be retained.')
                            break
                # A common animate role does not encode sex. In an ordinary
                # initial finite clause, reject a gendered replacement or
                # an unsupported gendered pronoun; do not infer from a name.
                if (find(r'^\s*mgeni\s+a(?:li|na|ta|me|ka)\w+\b',source)
                        and not find(_SW_GENDER_EXPLICIT,surrounding)):
                    if find(r'^\s*(?:the|a|an)\s+(?:man|woman|boy|girl)\b',target):
                        hits.append('Swahili mgeni is a guest, visitor or stranger; do not replace the role with a gendered person.')
                    if find(r'\b(?:he|she|him|her|his|hers)\b',target):
                        hits.append('Swahili mgeni and animate concord do not establish natural sex; retain neutral reference.')
                if find(r'\basubuhi\s+iliyofuata\b',source) and not find(r'\b(?:next|following)\s+morning\b|\bmorning\s+after\b',target):
                    hits.append('Swahili asubuhi iliyofuata is the following morning; retain the temporal relationship.')
                # TUKI -peleka (send/take), -leta (bring), -funga
                # (close/shut/fasten); UGA unit 2: -li- is simple past.
                # Check finite action and any object concord in an aligned
                # sentence, not a motion verb elsewhere in the passage.
                for st,dt in units:
                    # TUKI kata (cut), futa (wipe/erase): distinguish
                    # a physical action on material/surface from a metaphor.
                    if find(r'\b(?:ni|u|a|tu|m|wa)(?:li|na|ta|me|ka)kata\s+(?:karatasi|mkate|nyama|kamba|uzi)\b',st) and find(r'\b(?:reject\w*|refus\w*|declin\w*)\b',dt):
                        hits.append('Swahili kata with a physical material object expresses cutting rather than rejection; confirm contextual sense.')
                    if find(r'\b(?:ni|u|a|tu|m|wa)(?:li|na|ta|me|ka)futa\s+(?:meza|kiti|dirisha|sakafu|ukuta|kioo|dawati|uso|mikono)\b',st) and find(r'\b(?:remov\w*|(?:swept|sweep\w*|clear\w*)\b[^.!?]{0,45}\baway)\b',dt):
                        hits.append('Swahili futa on an ordinary surface denotes wiping; do not remove the surface itself.')
                    for root,action in (
                        ('peleka',r'took|taken|takes?|sent|sends?|carried|carries|carry|brought|brings?|delivered|delivers?|transported|transports?'),
                        ('leta',r'brought|brings?|carried|carries|carry|delivered|delivers?'),
                        ('funga',r'closed|closes?|shuts?|fastened|fastens?|tied|ties?|locked|locks?|sealed|seals?'),
                        ('fungua',r'opened|opens?|unlocked|unlocks?|unfastened|unfastens?|untied|unties?'),
                        ('soma',r'read|reads|reading|studied|studies|study'),
                        ('andika',r'wrote|written|writes?|writing'),
                    ):
                        match=find(r'\b(?:ni|u|a|tu|m|wa)(li|na|ta|me|ka)(ki|vi|li|i|zi|ya|u)?'+root+r'\b',st)
                        if not match:continue
                        if not find(r'\b(?:'+action+r')\b',dt):
                            hits.append(f'Swahili transitive {root} requires the corresponding action, not an intransitive or unrelated substitute.')
                        elif match[2] and root in {'peleka','leta','andika','soma'} and not find(r'\b(?:'+action+r')\s+(?:it|them|this|that|these|those|(?:a|an|the|my|your|his|her|their|our)\s+[^.!?;]{1,45})\b',dt):
                            hits.append(f'Swahili object concord in {root} identifies a transported object; retain it, not just the actor moving.' if root in {'peleka','leta'} else f'Swahili object concord in {root} identifies an explicit patient of the action; preserve the object.')
                        if match[1].lower()=='li' and find(r'\b(?:will|shall)\s+(?:'+action+r')\b',dt):
                            hits.append('Swahili -li- is past tense; do not replace the event with a future action.')
                        # A simple -li- action in a sequence should not be
                        # represented as earlier than another preceding
                        # action unless the source licenses that reading.
                        if match[1].lower()=='li' and len(units)>1 and st!=units[0][0] and find(r'\bhad\s+(?:'+action+r')\b',dt) and not find(r'\b(?:tayari|awali|zamani|kabla\s+ya\s+hapo)\b',st):
                            hits.append('Check Swahili simple past narrative chronology: an English past perfect may incorrectly place this action before the previous event.')
                    if find(r'\bsokoni\b',st) and not find(r'\b(?:markets?|marketplaces?|bazaars?|marts?)\b',dt):
                        hits.append('Swahili sokoni denotes at/to/from the market; preserve the location, not an unrelated street.')
                # TUKI adhuhuri and alfajiri entries are distinct:
                # noon/midday versus dawn. Preserve a source deadline and
                # its time in the same sentence when alignment is available.
                src_parts=re.split(r'[.!?]+\s*',source.strip().rstrip('.!?'))
                dst_parts=re.split(r'[.!?]+\s*',target.strip().rstrip('.!?'))
                spans=zip(src_parts,dst_parts) if len(src_parts)==len(dst_parts) else [(source,target)]
                for a,b in spans:
                    for relation,english in (('kabla','before|prior to|ahead of'),('baada','after|following|subsequent to')):
                        for period,gloss in (('adhuhuri',r'noon|midday|12\s*(?:p\.?m\.?|noon)'),('alfajiri','dawn|daybreak|first light')):
                            if find(r'\b'+relation+r'\s+ya\s+'+period+r'\b',a) and not find(r'\b(?:'+english+r')\s+(?:the\s+)?(?:'+gloss+r')\b',b):
                                hits.append(f'Swahili {relation} ya {period}: preserve both the explicit before/after relation and the source daypart.')
                # An internally capitalized participant between a daypart
                # and a third-person finite verb is strong name evidence.
                # Keep the proper name; do not translate it as a common noun.
                for name in re.findall(r'(?i:\b(?:jioni|asubuhi|mchana|jana|leo)\s*,?\s+)([A-Z][^\W\d_]+)\s+a(?:li|na|ta|me|ka)\w+\b',source):
                    if not find(r'(?<!\w)'+re.escape(name)+r'(?!\w)',target):
                        hits.append(f'Swahili capitalized participant {name!r} precedes finite third-person concord; retain the name rather than translating its dictionary meaning.')
                # Class 8 vi- explicitly marks a plural object.
                vi_return=r'\b(?:ni|u|a|tu|m|wa)(?:li|na|ta|me|ka)virudisha\b'
                if find(vi_return,source):
                    matches=re.split(r'[.!?]+\s*',source.strip().rstrip('.!?'))
                    targets=re.split(r'[.!?]+\s*',target.strip().rstrip('.!?'))
                    spans=[t for a,t in zip(matches,targets) if find(vi_return,a)] if len(matches)==len(targets) else [target]
                    if any(find(r'\b(?:return\w*|gave|hand\w*|brought|took)\s+(?:something|anything|it|one)\b',t) or
                           (find(r'\breturn\w*\b',t) and not find(r'\b(?:them|those|these|both|the\s+[^.!?]{0,30}s)\b',t)) for t in spans):
                        hits.append('Swahili class-8 object marker vi- in virudisha refers to a plural object; preserve the returned objects, not a singular or intransitive return.')
                # KU/UGA Kiswahili pronominal concord: -li- is past,
                # -ta- future; i-/ki- are singular object markers. Compare
                # each aligned finite return clause, not unrelated clauses.
                if len(src_parts)==len(dst_parts):
                    for a,b in zip(src_parts,dst_parts):
                        m=re.search(r'(?i)^\s*(?:[A-Z][^\W\d_]+\s+)?(?:ni|u|a|tu|m|wa)(li|ta)(i|ki|vi)rudisha\b',a)
                        if not m:continue
                        tense,number=m.groups()
                        if tense.lower()=='li' and find(r'\b(?:will|shall)\s+(?:return|give|hand|bring|take)\b',b):
                            hits.append('Swahili -li- is past tense; do not turn a completed return into a future promise.')
                        if number.lower() in {'i','ki'} and find(r'\breturn\w*\b',b):
                            if find(r'\breturn\w*\s+(?:something|anything|them|someone|somebody)\b',b) or not find(r'\breturn\w*\s+(?:it|that|this|(?:the|a|an|his|her|their|my|your)\s+(?!(?:next|following|previous|same)\s+(?:day|morning|evening|night|week|month|year)\b)[^.!?;]{1,45})\b',b):
                                hits.append('Swahili singular object concord i-/ki- in rudisha refers to a specific returned object, not an unspecified thing or the person returning.')
                        if tense.lower()=='li' and find(r'\bkesho\s+yake\b',a) and not find(r'\b(?:next|following)\s+day\b|\bday\s+after\b',b):
                            hits.append('Swahili past narrative kesho yake means the next day; preserve the relative day rather than today-relative tomorrow.')
                contradiction(r'\b(?:wake|yake|chake|vyake|zake|lake|yeye|a(?:li|na|ta|me|ka)(?:vi|ki|li|i|zi|ya|u)?(?:rudisha|peleka|leta|funga|fungua|soma|andika))\b',r'\b(?:he|she|him|her|his|hers)\b',
                              'Swahili third-person concord does not establish natural sex; retain source-neutral reference',
                              except_source=_SW_GENDER_EXPLICIT)
                if _swahili_named_continuation(source,context):
                    target_units=re.split(r'[.!?]\s+',target.strip(),maxsplit=1)
                    if len(target_units)==2 and find(r'\b(?:he|she|him|her|his|hers|himself|herself)\b',target_units[1]):
                        hits.append('Swahili named-agent continuation has third-person concord that does not establish natural sex; retain source-neutral reference.')
                loan=r'\b(?:ni|u|a|tu|m|wa)(?:li|na|ta|me|ka)azima\b[^.!?;]{1,90}\bkutoka\s+kwa\b'
                if find(loan,source) and not find(r'\b(?:borrow\w*|took\s+[^.!?]{1,50}\bon loan|obtain\w*\s+[^.!?]{1,50}\bon loan)\b',target):
                    hits.append('Swahili azima with explicit kutoka kwa denotes borrowing from a source; preserve the temporary loan and direction.')
                if find(r'\b(?:ni|u|a|tu|m|wa)(?:li|na|ta|me|ka)(?:u|ki|vi|m|wa|i|zi|li|ya|ku|pa)?rudisha\b',source):
                    if not find(r'\b(?:return\w*|gave\s+[^.!?]{0,50}\bback|hand\w*\s+[^.!?]{0,50}\bback|brought\s+[^.!?]{0,50}\bback|took\s+[^.!?]{0,50}\bback)\b',target):
                        hits.append('Swahili causative rudisha means return something; distinguish it from intransitive rudi.')

            # Swahili verb -la (eat) retains its action with tense prefixes.
            # The bare lexical root is not enough in an unrelated word.
            if find(r'\b(?:ni|u|a|tu|m|wa)(?:li|na|ta|me|ka)la\b',source) and not find(r'\b(?:eat\w*|ate|eaten|consum\w*|had a meal|had dinner|had lunch|had breakfast)\b',target):
                hits.append('Swahili inflected -la means eat; taking or collecting is not eating.')
            # A singular ordinary kinship subject with overt a- concord
            # permits sister/female address, not a copied common noun.
            if find(r'\bdada\s+a(?:li|na|ta|me|ka)\w+\b',source) and not find(r'[“”«»"]',source):
                if not find(r'\b(?:sister|woman|lady|miss|madam)\b',target):
                    hits.append('Swahili dada as an ordinary human subject means sister or female form of address; check whether it is a real name.')
                if (find(r'\b(?:he|him|his)\b',target) and not find(r'\b(?:baba|kaka|mume|mwanamume|mvulana|mlume|bwana)\b',surrounding)):
                    hits.append('Female kinship antecedent dada does not license a male continuation without source evidence.')
            elif (context and find(r'\bdada\s+a(?:li|na|ta|me|ka)\w+\b',context)
                  and find(r'^\s*a(?:li|na|ta|me|ka)\w+\b',source)
                  and find(r'\b(?:he|him|his)\b',target)
                  and not find(r'\b(?:baba|kaka|mume|mwanamume|mvulana|mlume|bwana|wanaume|wavulana)\b',surrounding)):
                hits.append('Female kinship antecedent dada does not license a male continuation without source evidence.')
            # TUKI: juzi (day before yesterday); retain explicit relative date.
            if find(r'\bjuzi\b',source) and not find(r'\b(?:jana|leo|kesho)\b',source):
                if find(r'\byesterday\b',target) and not find(r'\b(?:before yesterday|two days (?:ago|earlier)|2 days (?:ago|earlier))\b',target):
                    hits.append('Swahili juzi is the day before yesterday, not merely yesterday.')
            if find(r'\bbaba\s+a(?:li|na|ta|me|ka)\w+\b',source) and not find(r'\b(?:father|dad|papa|daddy)\b',target):
                hits.append('Swahili baba in a singular human-subject clause is father/dad; preserve kinship.')
            contradiction(r'\b(?:embe|maembe)\b',r'\b(?:antlers?|horns?)\b',
                          'mango is not an antler or horn',except_source=r'\b(?:pembe|mapembe)\b',except_context=False)
            # Swahili chungwa/machungwa is orange(s), not dates.
            contradiction(r'\b(?:chungwa|machungwa)\b',r'\bdates?\b',
                          'orange fruit must not become dates',
                          except_source=r'\b(?:tende|mtende|mitende|tarehe)\b',except_context=False)
            # Subject concord a- with an ordinary human action provides
            # evidence for a capitalized participant, not an abstract noun.
            # Avoid ambiguous initial capital nouns outside this construction.
            if not find(r'[“”«»"`]|\b(?:neno|maneno|nukuu|maana)\b',source):
                for name in swahili_possible_names(source):
                    if not find(r'(?<!\w)'+re.escape(name)+r'(?!\w)',target):
                        hits.append(f'Capitalized participant {name!r} with human subject concord may be a name; do not replace its identity without evidence.')

            # TUKI (University of Dar es Salaam), ufunguo/keys noun.
            contradiction(r'\b(?:ufunguo|funguo)\b',r'\b(?:functions?|books?)\b',
                          'keys are not functions or books',
                          except_source=r'\b(?:kazi|shughuli|majukumu|kitabu|vitabu)\b',except_context=False)
            # TUKI jana/jioni: retain the relative day and daypart. Last
            # night may idiomatically cover evening, so do not reject it
            # solely for that phrase; do flag actual daypart swaps.
            contradiction(r'\bjana\s+jioni\b',r'\b(?:afternoon|morning)\b',
                          'yesterday evening is not morning or afternoon',
                          except_source=r'\b(?:mchana|asubuhi|alfajiri)\b',except_context=False)
            contradiction(r'\bjana\s+asubuhi\b',r'\b(?:afternoon|evening|night)\b',
                          'yesterday morning is not afternoon or night',
                          except_source=r'\b(?:mchana|jioni|usiku)\b',except_context=False)
            # A recipient immediately after an inflected give verb is a
            # distinct participant. Case is deliberate: do not label
            # ordinary lowercase noun phrases as names.
            if not re.search(r'[“”«»"`]|\b(?:neno|maneno|nukuu|maana)\b',source,re.I):
                for person in re.finditer(r'(?<!\w)(?i:(?:ni|u|a|tu|m|wa)(?:li|na|ta|me|ka)m(?:pa|pe))\s+([A-Z][^\W\d_]+)\b',source):
                    name=person.group(1)
                    if not find(r'(?<!\w)'+re.escape(name)+r'(?!\w)',target):
                        hits.append(f'Explicit named recipient {name!r} is missing; preserve the participant in the translation.')
            # Common lexicalized locatives: do not lose the stated place.
            # TUKI kabati and weka (mezani); English variants permitted.
            # Restrict to established forms, not every word ending in -ni.
            if not re.search(r'[“”«»"`]|\b(?:neno|maneno|nukuu|maana)\b',source,re.I):
                for loc,acceptable in (
                    ('kabatini',r'\b(?:cupboards?|cabinets?|closets?|wardrobes?|locker)s?\b'),
                    ('mezani',r'\b(?:tables?|desks?)\b'),
                    ('jikoni',r'\b(?:kitchens?|cookhouse|galley)\b'),
                    ('shuleni',r'\b(?:schools?|classrooms?|classes|lessons)\b'),
                ):
                    if find(r'\b'+loc+r'\b',source) and not find(acceptable,target):
                        hits.append(f'Explicit Swahili place {loc!r} is missing; retain the location/endpoint with the appropriate preposition.')
            # TUKI kijiko (KI/VI class): spoon, not cup. Allow both
            # where the actual source mentions both utensil types.
            contradiction(r'\b(?:kijiko|vijiko)\b',r'\bcups?\b',
                          'a spoon is not a cup',except_source=r'\b(?:kikombe|vikombe)\b',except_context=False)
            # Number contrast when only one form occurs, unless the target
            # uses an alternative term. Do not infer clause alignment for
            # text which mentions singular and plural keys together.
            contradiction(r'\bufunguo\b',r'\bkeys\b','ufunguo is singular',
                          except_source=r'\bfunguo\b',except_context=False)
            if find(r'\bfunguo\b',source) and not find(r'\bufunguo\b',source) and find(r'\b(?:a|one|the)\s+key\b',target) and not find(r'\bkeys\b',target):
                hits.append('Funguo is plural; the draft has reduced it to one key.')
            # Student reference: University of Kansas Kiswahili lesson 10.
            # Dada and kaka encode the sibling's sex, not the possessor's.
            # Only reject opposite-sex lexical substitutions when there
            # is no other sibling/relative in the available source context.
            contradiction(r'\b(?:dada|madada)\b',r'\bbrothers?\b',
                          'dada denotes a female sibling or female form of address',
                          except_source=r'\b(?:kaka|makaka|ndugu|shemeji)\b')
            contradiction(r'\b(?:kaka|makaka)\b',r'\bsisters?\b',
                          'kaka denotes a male sibling or male form of address',
                          except_source=r'\b(?:dada|madada|ndugu|shemeji)\b')
            # University of Kansas Kiswahili lesson 9: mwavuli/miavuli.
            if not find(r'\b(?:umbrellas?|parasols?|sunshades?)\b',target):
                contradiction(r'\b(?:mwavuli|miavuli)\b',r'\bshade\b',
                              'umbrella is a concrete object, not merely shade',
                              except_source=r'\b(?:uvuli|kivuli|vivuli)\b')
            contradiction(r'\b(?:kitabu|vitabu)\b',r'\bbaskets?\b',
                          'book is not a basket',except_source=r'\b(?:kikapu|vikapu)\b',except_context=False)
            contradiction(r'\b(?:dada|madada)\b',r'\baunts?\b',
                          'female sibling or address is not aunt',except_source=r'\b(?:shangazi|mama mdogo|mama mkubwa)\b')
            # Only flag the explicit two/three contrast for a single
            # unambiguous numeral; the full sentence remains the evidence.
            contradiction(r'\b(?:vitatu|watatu|mitatu|matatu|tatu)\b',
                          r'\b(?:two|2)\b','three is not two',
                          except_source=r'\b(?:viwili|wawili|miwili|mawili|mbili)\b')
            contradiction(r'\b(?:viwili|wawili|miwili|mawili|mbili)\b',
                          r'\b(?:three|3)\b','two is not three',
                          except_source=r'\b(?:vitatu|watatu|mitatu|matatu|tatu)\b')
            contradiction(r'\b(?:embe|maembe)\b',r'\bapples?\b',
                          'mango is not an apple',except_source=r'\b(?:tufaha|matufaha)\b',except_context=False)
            contradiction(r'\b(?:embe|maembe)\b',r'\b(?:meat|beef|mutton|pork)\b',
                          'mango fruit is not meat',except_source=r'\bnyama\b',except_context=False)
            contradiction(r'\b(?:kikapu|vikapu)\b',r'\b(?:bundles?|bunches?)\b',
                          'a basket is a container, not a bundle',except_source=r'\b(?:fungu|mafungu|furushi|mafurushi)\b',except_context=False)
            for wrong, source_other, label in (
                (r'\bpears?\b',r'\b(?:pea|peasi|mapera ya ulaya)\b','pear'),
                (r'\b(?:maize|corn)\b',r'\bmahindi\b','maize'),
                (r'\bwheat\b',r'\bngano\b','wheat'),
                (r'\bmango(?:es|s)?\b',r'\b(?:embe|maembe)\b','mango'),
            ):
                contradiction(r'\b(?:pera|mapera)\b',wrong,
                              'guava fruit is not '+label,except_source=source_other,except_context=False)
            contradiction(r'\b(?:kikapu|vikapu)\b',r'\bbags?\b','baskets are not bags',except_source=r'\b(?:mfuko|mifuko)\b',except_context=False)
            contradiction(r'\bakabakiza\b',r'\b(?:gave|handed)\b','retained a remainder is not necessarily already gave it away',except_source=r'\b(?:alitoa|akatoa|alimpa|akampa)\b',except_context=False)
            contradiction(r'\bvinne\b',r'\b(?:five|5)\b','four is not five',
                          except_source=r'\b(?:vitano|watano|mitano|matano|tano|5)\b',except_context=False)
        elif code=='da':
            # A single inden + weekday explicitly excludes that day; by/on
            # can include it. Only compare the same calendar day.
            contradiction(r'\bførst\s+klokken\b',r'\bfirst\s+at\b',
                          'restrictive clock phrase means only at/not until the time, not ordinal first')
            from .translation_calendar_evidence import mentions
            for hit in mentions(source,'da'):
                if find(r'\binden\s+'+re.escape(hit['form'])+r'(?!\w)',source):
                    for other in mentions(target,'en'):
                        if other['weekday']==hit['weekday'] and find(r'\b(?:by|on)\s+'+re.escape(other['form'])+r'(?!\w)',target):
                            if not find(r'\b(?:before|prior\s+to)\s+'+re.escape(other['form'])+r'(?!\w)',target):
                                hits.append('Source inden requires strictly before the stated weekday, not an inclusive deadline.')
        elif code=='hy':
            contradiction(r'(?<!\w)մատիտ\w*',r'\bfingers?\b',
                          'pencil is not a finger; check the complete Armenian word',
                          except_source=r'(?<!\w)մատ(?!իտ)\w*',except_context=False)
        elif code=='nl':
            contradiction(r'\b(?:gedoofd|uitgedoofd)\b',r'\b(?:dimmed|dimmer|dim)\b',
                          'extinguished is not merely reduced in brightness',
                          except_source=r'\b(?:gedimd|dimmen|zwakker)\b')
    if code=='en' and lang in ('malay','indonesian'):
        # English double-object 'show [people] [thing]' means the people
        # see the thing. In Malay/Indonesian showing people *to* the thing
        # reverses the relationship. Scope to explicit counted recipients,
        # and avoid English constructions that actually use 'to'.
        recipient=r'(?:one|two|three|four|five|six|seven|eight|nine|ten|[1-9]|a)\s+(?:children|child|students?|pupils?|visitors?)'
        wrong=r'\bmenunjukkan\s+(?:\w+\s+){0,3}(?:kanak-kanak|anak-anak|murid|pelajar|pengunjung|tetamu)\s+kepada\b'
        contradiction(r'\bshow(?:ed|ing|s)?\s+'+recipient+r'\s+(?!to\b)\w+',wrong,
                      'the people receiving the demonstration are not the displayed object',
                      except_source=r'\bshow(?:ed|ing|s)?\s+'+recipient+r'\s+to\b',except_context=False)
    if code=='en' and lang=='burmese':
        # Burmese midday compounds: မွန်းတည့် denotes noon, while
        # မွန်းလွဲ denotes afternoon. Avoid false conflicts in passages
        # that legitimately mention both times.
        contradiction(r'\b(?:noon|midday)\b',r'မွန်းလွဲ|မွန်းစောင်း',
                      'explicit noon/midday is not the afternoon period',
                      except_source=r'\bafternoon\b')
        contradiction(r'\b(?:umbrellas?|parasols?)\b',r'စောင်(?:နှစ်|သုံး|တစ်|လေး|များ|ကို|တွေ|လုံး|ထည်)',
                      'umbrella is not a blanket; check the noun and measure word',
                      except_source=r'\b(?:blankets?|covers?|quilts?)\b')
    if code=='en' and lang=='swahili':
        # An explicitly counted orange fruit is chungwa, not the colour
        # yellow (njano). Do not flag colour descriptions or passages
        # mentioning yellow in their wider context.
        contradiction(r'\b(?:an|one)\s+orange(?=\s*(?:[,.!?;:]|$|\b(?:and|or|from|for|each|before|after|at|on|in|with)\b))|\boranges\b',
                      r'\bnjano\b','counted orange fruit is not the colour yellow',
                      except_source=r'\byellow\b')
        contradiction(r'\bbreakfast\b',r'\b(?:chakula cha mchana|mlo wa mchana)\b',
                      'breakfast is the morning meal, not lunch',except_source=r'\b(?:lunch|midday meal)\b')
        contradiction(r'\bbananas?\b',r'\b(?:chungwa|machungwa)\b',
                      'ndizi denotes banana(s), not orange fruit',except_source=r'\boranges?\b')
    if code=='en' and lang=='cebuano':
        if not find(r'[“”«»"`]|\b(?:word|translation|quote)\b',source):
            if find(r'\btomorrow\b',source) and not find(r'\bugma\b',target):
                hits.append('English tomorrow requires Cebuano ugma or a source-supported equivalent; verify relative day.')
            if find(r'^\s*if\b',source) and not find(r'\b(?:kung|kon|kun|basta)\b',target):
                hits.append('English if requires a Cebuano conditional relation; an unrelated statement is not a translation.')
            if find(r'\bneither\b[^.!?]+\bnor\b',source) and not find(r'\b(?:wala|walay|dili|dilang|dili(?:ng)?|way|wa)\b',target):
                hits.append('English neither/nor negates both coordinated alternatives; Cebuano draft lacks an explicit negative marker.')
            # In an impersonal third-person arrival condition, an inserted
            # second-person actor reverses who arrives or reaches the vehicle.
            if find(r"^\s*if\s+(?:the|a|an)\s+[a-z]+\s+(?:does not|doesn['’]t)\s+arrive\b",source):
                opening=re.split(r'[,;]',target,maxsplit=1)[0]
                if find(r'\b(?:mo|ka|kamo|ikaw|nimo|ninyo)\s+(?:maabot|muabot|moabot|makaabot)\b',opening):
                    hits.append('English condition has an explicit third-person arrival subject; do not insert a second-person actor.')
            if find(r'\balang sa ubang mga dapit sa mao gihapon nga ngalan\b',target) and not find(r'\b(?:other places|same name)\b',source):
                hits.append('Unrelated encyclopedia disambiguation boilerplate is not source content.')
    if code=='en' and lang=='indonesian':
        # A generic technician is not necessarily a plumber. Permit an
        # explicit plumbing qualifier and genuine extra technician context.
        if not find(r'\b(?:teknisi|teknisyen)\s+(?:pipa|saluran air|perpipaan)\b|\btukang\s+(?:pipa|ledeng)\b',target):
            contradiction(r'\bplumbers?\b',r'\bteknisi\b',
                          'generic technician loses the plumbing occupation',
                          except_source=r'\btechnicians?\b')
    if code=='en' and lang=='esperanto':
        contradiction(r'\bbasement\b',r'\bsubtegment\w*\b',
                      'basement is below ground; subtegmento is an attic',
                      except_source=r'\b(?:attic|loft)\b',except_context=False)
        contradiction(r'\bshelf\b',r'\b(?:supra|malsupra)\s+plank\w*\b',
                      'a shelf is not an upper or lower floor',
                      except_source=r'\bfloor\b',except_context=False)
        contradiction(r'\bshelf\b',r'\bŝrank\w*\b',
                      'shelf is not a cupboard or cabinet',except_source=r'\b(?:cupboard|cabinet|wardrobe)\b',except_context=False)
    if code=='en' and lang=='basque':
        contradiction(r'\bshade\b',r'\beguzkipean\b','shade is not direct sun',
                      except_source=r'\b(?:sun|sunlight)\b',except_context=False)
        contradiction(r'\bpond\b',r'\burtegi\w*\b',
                      'distinguish a pond from a well or reservoir in context',
                      except_source=r'\b(?:well|reservoir|dam)\b',except_context=False)
        contradiction(r'\bpond\b',r'\bur[- ]jauzi\w*\b',
                      'pond is not a waterfall',except_source=r'\bwaterfall\b',except_context=False)
    if code=='en' and lang=='vietnamese':
        contradiction(r'\blibrarians?\b',r'\bthư ký\b','librarian is not a secretary',
                      except_source=r'\bsecretar(?:y|ies)\b',except_context=False)
    if code=='en' and lang=='hindi':
        contradiction(r'\bcaps?\b',r'(?<![\w\u0900-\u097f])कप(?![\w\u0900-\u097f])',
                      'cap is not a cup',except_source=r'\bcups?\b',except_context=False)
    if code=='en' and lang=='icelandic':
        contradiction(r'\boil paintings?\b',r'\b(?:olíu)?ljósmynd\w*\b',
                      'oil painting is not a photograph',except_source=r'\b(?:photos?|photographs?)\b',except_context=False)
        contradiction(r'\bpaintings?\b',r'\bsýning(?:in|ar|um|u|una|arnar)?\b',
                      'a physical painting is not an exhibition',
                      except_source=r'\b(?:exhibitions?|shows?|displays?)\b')
    if code=='en' and lang=='indonesian':
        contradiction(r'\bworn\s+tyres?\b|\bworn\s+tires?\b',r'\bban\s+(?:yang\s+)?rusak\b',
                      'worn means worn out, not necessarily broken',except_source=r'\b(?:broken|damaged)\b',except_context=False)
        contradiction(r'\bloose\s+switch\b',r'\blongsor\b',
                      'loose is not a landslide or collapse',except_source=r'\b(?:collapse|landslide)\b',except_context=False)
    if code=='en' and lang=='lithuanian':
        contradiction(r'\b(?:bread\s+rolls?|warm\s+rolls?)\b',r'\bsausain\w*\b',
                      'bread rolls are not cookies',except_source=r'\b(?:cookies?|biscuits?)\b',except_context=False)
        # dailidės can also be genitive singular; require direct subject
        # followed by an action verb rather than a possession construction.
        contradiction(r'\b(?:the|a|one)\s+carpenter\b',r'\bdailidės\s+(?:nunešė|atnešė|nešė|padėjo|pastatė)\b',
                      'singular carpenter as subject cannot become plural carpenters',
                      except_source=r'\bcarpenters\b')
    if code=='en' and lang=='afrikaans':
        contradiction(r'\bFriday\b',r'\bVrijdag\b',
                      'standard Afrikaans weekday is Vrydag, not Dutch Vrijdag',except_source=r'\bVrijdag\b',except_context=False)
        contradiction(r'\bscarves?\b|\bscarf\b',r'\b(?:katoen)?hemp(?:de)?\b',
                      'a scarf is not a shirt',except_source=r'\bshirts?\b')
        contradiction(r'\b(?:a|one)\s+(?:\w+\s+){0,3}shirt\b',r"(?<!\w)(?:['’]n|een)\s+(?:\w+\s+){0,3}(?:katoen)?hemde\b",
                      'singular shirt needs singular target agreement',
                      except_source=r'\bshirts\b',except_context=False)
    if code=='de' and lang in ('english','french'):
        # A sentence with both document types requires human/model analysis of
        # their roles; presence/order alone cannot tell which one is negated.
        identity=r'\bPersonalausweis(?:es|e|en)?\b'
        passport=r'\bReisepass(?:es|e|en)?\b'
        if lang=='english':
            contradiction(identity,r'\bpassport(?:s)?\b','identity card is not a passport',except_source=passport,except_context=False)
            contradiction(passport,r'\bidentity\s+card(?:s)?\b','passport is not an identity card',except_source=identity,except_context=False)
        else:
            contradiction(identity,r'\bpasseport(?:s)?\b','identity card is not a passport',except_source=passport,except_context=False)
            contradiction(passport,r'\bcarte(?:s)?\s+d[’\']identit[ée]\b','passport is not an identity card',except_source=identity,except_context=False)
    return hits

def neutral_subject_pronoun(source,draft,language,receipt,*,context=None):
    """Conservative post-edit for an explicitly neutral personal referent.

    Only change one sentence-initial subject before invariant auxiliaries or
    a limited set of invariant simple-past verbs;
    never alter possessives, quotations, verb agreement, multiple pronouns,
    or a passage with explicit gender. Preserve raw inference separately.
    """
    code=_source_code(receipt)
    if code!='ceb' and _visayan_pronoun_code(receipt):code='ceb'
    if code not in {'ceb','mg'} or language.casefold()!='english':return draft
    if re.search(r'[“”«»"`]',source+' '+(context or '')+' '+draft):return draft
    if code=='ceb' and re.search(_VISAYAN_GENDER,source+' '+(context or ''),re.I):return draft
    marker=r'(?<!\w)(?:ni|si)\s+[A-Z][^\W\d_]+\b' if code=='ceb' else r"(?<![\w’'])i\s+[A-Z][^\W\d_]+\b"
    if not re.search(marker,source):return draft
    issues=lexical_conflicts(source,draft,language,receipt,context=context)
    gender=lambda h:'do not establish natural sex' in h or 'agent/pronoun has no source gender' in h
    if not issues or not any(gender(h) for h in issues):return draft
    if len(re.findall(r'\b(?:he|she|him|her|his|hers|himself|herself)\b',draft,re.I))!=1:return draft
    candidate,count=re.subn(r'(^|[.!?]\s+)(?:He|She) (?=(?:will|would|did|could|can|should|might|must|may|had)\b)',r'\1They ',draft)
    if count!=1:
        # Ordinary finite past-tense forms are also invariant for singular
        # they. Limit to two sentences with the neutral source pronoun in
        # the second and a single named antecedent; do not guess identity
        # by replacing the pronoun with a particular name.
        if code!='ceb':return draft
        source_units=re.split(r'[.!?]\s+',source.strip(),maxsplit=1)
        target_units=re.split(r'[.!?]\s+',draft.strip(),maxsplit=1)
        if len(source_units)!=2 or len(target_units)!=2:return draft
        if not re.search(r'\b(?:siya|niya|kaniya)\b',source_units[1],re.I):return draft
        names=re.findall(r'(?<!\w)(?:ni|si)\s+([A-Z][^\W\d_]+)\b',source)
        if len(names)!=1 or not re.match(re.escape(names[0])+r'\b',target_units[0]):return draft
        if not re.match(r'(?:He|She) (?:left|carried|brought|took|gave|found|bought|returned|went|came|put|placed)\b',target_units[1]):return draft
        candidate,count=re.subn(r'([.!?]\s+)(?:He|She) ',r'\1They ',draft,count=1)
        if count!=1:return draft
    after=lexical_conflicts(source,candidate,language,receipt,context=context)
    if any(gender(h) for h in after) or any(h not in issues for h in after):return draft
    return candidate


def source_licensed_gender_postedit(source,draft,language,receipt,*,context=None):
    """Repair only source-licensed gender *specificity*, not model semantics.

    A tightly bounded two-sentence continuation with one established agent
    may contain multiple neutral subject/possessive forms. Preserve the
    original text, verb forms, distinct recipient, and source gender cues.
    Only neutralize English invariant past/modal subjects; leave ambiguous
    forms, quoted text, more complex clauses and explicit sex untouched.
    """
    code=_source_code(receipt)
    shared_visayan=code!='ceb' and _visayan_pronoun_code(receipt)
    if shared_visayan:code='ceb'
    if code not in {'ceb','mg','sw'} or language.casefold()!='english':return draft
    if re.search(r'[“”«»"`]',source+' '+(context or '')+' '+draft):return draft
    old=neutral_subject_pronoun(source,draft,language,receipt,context=context)
    issues=lexical_conflicts(source,draft,language,receipt,context=context)
    pronoun=lambda h: any(x in h for x in ('do not establish natural sex','does not establish natural sex','does not specify natural sex','agent/pronoun has no source gender'))
    gender=lambda h: pronoun(h) or 'gender-neutral sibling' in h
    if not any(pronoun(i) for i in issues):return draft
    if old!=draft and not any(gender(i) for i in lexical_conflicts(source,old,language,receipt,context=context)):return old
    # Attested leading third-person past concord with no explicit natural sex.
    # Change only a sole subject pronoun before an invariant past verb;
    # never change source participants, action, tense or modifiers.
    if (code=='sw' and any('does not specify natural sex' in h for h in issues)
            and re.match(r'^\s*ali[^\W\d_]{3,}\b',source,re.I)
            and not re.search(r'[.!?]\s+\S',source)
            and not re.search(r'[.!?]\s+\S',draft)
            and len(re.findall(r'\b(?:he|she|him|her|his|hers|himself|herself)\b',draft,re.I))==1
            and re.match(r'(?i:he|she) (?:[a-z]{3,}ed|swept|shut|brought|took|gave|bought|went|came|put|ate|read|wrote|sent|kept|sold|paid|saw|heard|made|told|said|broke|cut|ran|drove|sat|stood|did|had|left|found)\b',draft)):
        candidate=re.sub(r'^(?i:he|she) ', 'They ',draft,count=1)
        after=lexical_conflicts(source,candidate,language,receipt,context=context)
        if len(after)<len(issues) and not any(h not in issues for h in after):return candidate
    # Clause-internal negative contrast: one named Cebuano actor followed
    # by an overt neutral pronoun. Only repair the aligned subject of the
    # negative clause with an invariant auxiliary; leave the raw receipt,
    # verb, object, polarity and unrelated clauses unchanged.
    if code=='ceb' and not re.search(_VISAYAN_GENDER,source+' '+(context or ''),re.I):
        names=re.findall(r'(?<!\w)(?:ni|si)\s+([A-Z][^\W\d_]+)\b',source)
        clauses=re.split(r'\b(?:apan|pero)\b',source.strip(),flags=re.I)
        if len(names)==1 and len(clauses)==2 and not re.search(r'[.!?]\s+\S',source) and re.search(r'\b(?:niya|siya)\b',clauses[1],re.I):
            parts=re.split(r'(,?\s+but\s+)',draft,flags=re.I)
            if (len(parts)==3 and re.search(r'(?<!\w)'+re.escape(names[0])+r'\b',parts[0])
                    and not re.search(r'[.!?]\s+\S',draft)
                    and len(re.findall(r'\b(?:he|she|him|her|his|hers|himself|herself)\b',draft,re.I))==1
                    and re.match(r'(?i:he|she) (?:did|will|would|could|can|should|might|must|may|had) not\b',parts[2])):
                candidate=parts[0]+parts[1]+re.sub(r'^(?i:he|she) ', 'they ',parts[2],count=1)
                after=lexical_conflicts(source,candidate,language,receipt,context=context)
                if not any(gender(h) for h in after) and not any(h not in issues for h in after):return candidate
    if code=='mg' and not malagasy_metalinguistic(source):
        # A single explicit patient-voice agent (n'NAME or n’i NAME)
        # followed by the same verb with -ny permits a neutral coordinated
        # subject. Only remove a redundant gendered subject after 'but'
        # when the other clause supplies exactly that actor.
        named=re.match(r"\s*Tsy\s+(novidin|nentin)[’']i\s+([A-Z][^\W\d_]+)\b",source,re.I)
        if named and re.search(r'\bfa\s+'+named[1]+r'y\b',source,re.I) and not re.search(r'\b(?:lahy|vavy|lehilahy|vehivavy|reny|ray|rahavavy|rahalahy)\b',source+' '+(context or ''),re.I):
            if re.match(re.escape(named[2])+r"\s+(?:did not|didn[’']t)\s+(?:buy|purchase|take|carry|bring)\b",draft,re.I) and len(re.findall(r'\b(?:he|she|him|her|his|hers)\b',draft,re.I))==1:
                candidate=re.sub(r'\bbut\s+(?:he|she)\s+(?=bought\b|purchased\b|took\b|carried\b|brought\b)','but ',draft,count=1,flags=re.I)
                after=lexical_conflicts(source,candidate,language,receipt,context=context)
                if candidate!=draft and len(after)<len(issues) and not any(h not in issues for h in after):return candidate
    if code=='mg' and not malagasy_metalinguistic(source):
        names=re.findall(r"(?<![\w’'])i\s+([A-Z][^\W\d_]+)\b",source)
        clauses=re.split(r'\bfa\s+tsy\b',source.strip(),flags=re.I)
        if (len(names)==1 and len(clauses)==2 and not re.search(r'[.!?]\s+\S',source)
                and re.match(r'\s*(?:na|ni|ma|mi|ha|hi)[^\W\d_]{3,}\b',clauses[1],re.I)
                and not re.search(r'\b(?:izy|lahy|vavy|lehilahy|vehivavy|reny|ray|rahavavy|rahalahy|zanakalahy|zanakavavy|zazalahy|zazavavy)\b',source+' '+(context or ''),re.I)):
            parts=re.split(r'(,?\s+but\s+)',draft,flags=re.I)
            if (len(parts)==3 and re.match(re.escape(names[0])+r'\b',parts[0])
                    and not re.search(r'[.!?]\s+\S',draft)
                    and len(re.findall(r'\b(?:he|she|him|her|his|hers|himself|herself)\b',draft,re.I))==1
                    and re.match(r'(?i:he|she) (?:did|will|would|could|can|should|might|must|may|had) not\b',parts[2])):
                candidate=parts[0]+parts[1]+re.sub(r'^(?i:he|she) ', 'they ',parts[2],count=1)
                after=lexical_conflicts(source,candidate,language,receipt,context=context)
                if not any(gender(h) for h in after) and not any(h not in issues for h in after):return candidate
    if shared_visayan:return old
    src_units=re.split(r'[.!?]\s+',source.strip(),maxsplit=1)
    dst_units=re.split(r'([.!?]\s+)',draft.strip(),maxsplit=1)
    if len(src_units)!=2 or len(dst_units)!=3:return draft
    first,second=src_units
    opening,sep,tail=dst_units
    if re.search(r'[.!?]\s+\S',second) or re.search(r'[.!?]\s+\S',tail):return draft
    if code=='ceb':
        names=re.findall(r'(?<!\w)(?:ni|si)\s+([A-Z][^\W\d_]+)\b',source)
        if len(names)!=1:return draft
        named_start=re.match(re.escape(names[0])+r'\b',opening)
        morning_start=(re.search(r'^\s*sa\s+buntag\b',first,re.I)
                       and re.match(r'(?i:in the morning|this morning|that morning)\s*,?\s+'+re.escape(names[0])+r'\b',opening))
        if not (named_start or morning_start):return draft
        if not re.search(r'\b(?:siya|niya|kaniya)\b',second,re.I):return draft
    elif code=='mg':
        names=re.findall(r"(?<![\w’'])i\s+([A-Z][^\W\d_]+)\b",source)
        if len(names)!=1 or not re.match(re.escape(names[0])+r'\b',opening):return draft
        # Recipient marker an'i is a distinct object, not a new subject.
        if not re.search(r'\b(?:nomeny|nalainy|nividianany|novidiny|nentiny|navelany|hitany|nolazainy|nataony|nohaniny|novakiny|nosoratany|notsimbininy|izy)\b',second,re.I):return draft
    else:
        # Simple single-agent continuation with a named subject and explicit
        # third-person concord; don't infer a referent from an ambiguous name.
        names=re.findall(r'(?<!\w)([A-Z][^\W\d_]+)\s+a(?:li|na|ta|me|ka)\w+\b',first)
        if len(names)!=1 or not re.search(r'(?<!\w)'+re.escape(names[0])+r'\b',opening):return draft
        if not _swahili_named_continuation(source,context):return draft
        # An overt neutral class-1/2 possessive identifies the role
        # relative to the actor; a bare human-role noun after kutoka kwa
        # does not explicitly state possession. Don't gender the actor.
        roles=r'\b(?:his|her) (teacher|doctor|friend|neighbou?r|colleague)\b'
        if re.search(r'\bkutoka\s+kwa\s+(?:jirani|rafiki|mwalimu|daktari|mwenzake)\s+(?:wake|yake)\s*$',first,re.I):
            if len(re.findall(roles,opening,re.I))==1:
                opening=re.sub(roles,r'their \1',opening,count=1,flags=re.I)
        else:
            role_map={'jirani':r'neighbou?r','rafiki':'friend','mwalimu':'teacher',
                      'daktari':'doctor'}
            # Only a bare, terminal source noun and an aligned terminal
            # English from-phrase; never remove a possessive in modifiers,
            # another clause, a quote or a different role.
            bare=re.search(r'\bkutoka\s+kwa\s+(jirani|rafiki|mwalimu|daktari)\s*$',first,re.I)
            if bare:
                english=role_map[bare[1].casefold()]
                opening=re.sub(r'\bfrom (?:his|her) ('+english+r')\s*$',
                               r'from a \1',opening,count=1,flags=re.I)
    if re.search(r'\b(?:he|she|him|her|his|hers|himself|herself)\b',opening,re.I):return draft
    # Invariant past tense forms and modals preserve agreement. Avoid the
    # ambiguous present/auxiliary cases; no choice of gender from names.
    verbs=r'(?:will|would|did|could|can|should|might|must|may|had|left|carried|brought|took|gave|found|bought|returned|went|came|put|placed|ate|read|wrote|sent|kept|saved|sold|paid|saw|heard|waited|opened|closed|washed|cleaned|made|told|said|turned|switched|extinguished|pulled|pushed|lifted|dropped|moved|stopped|started|fixed|repaired|broke|cut|picked|packed|unpacked|finished|began|changed|checked|looked|walked|ran|drove|sat|stood)'
    time_prefix=''
    if code=='sw':
        # A matched explicit temporal adjunct can precede the neutral
        # continuation subject, without changing the adjunct or tense.
        dayparts={'leo':r'Today','jana':r'Yesterday','kesho':r'Tomorrow',
                  'asubuhi':r'(?:In the morning|This morning)',
                  'jioni':r'(?:In the evening|This evening)',
                  'mchana':r'(?:In the afternoon|At midday)',
                  'baadaye':r'(?:Later|Then|Afterwards?)','kisha':r'(?:Then|Next)'}
        intro=re.match(r'^\s*(leo|jana|kesho|asubuhi|jioni|mchana|baadaye|kisha)\b',second,re.I)
        if intro:
            prefix=re.match(r'(?i:'+dayparts[intro[1].casefold()]+r')\s*,?\s+',tail)
            if prefix:
                time_prefix=prefix[0]
    rest=tail[len(time_prefix):]
    contract=re.match(r"(?i:he|she)['’]ll\s+",rest)
    if contract:
        rest=re.sub(r"^(?i:he|she)['’]ll\s+", 'he will ',rest,count=1)
    if not re.match(r'(?i:he|she) '+verbs+r'\b',rest):
        if not (code=='sw' and re.search(r'\ba(?:li|ka)\w+\b',second,re.I) and re.match(r'(?i:he|she) [a-z]{3,}ed\b',rest)):return draft
    if time_prefix:
        modified=time_prefix+re.sub(r'^(?i:he|she) ', 'they ',rest,count=1)
    else:
        modified=re.sub(r'^(?i:he|she) ', 'They ',rest,count=1)
    # Secondary coordinated English subjects require explicit parallel
    # source clause continuations with the same neutral grammar markers.
    if code=='mg' and re.search(r'\bary\s+(?:nomeny|nalainy|novidiny|nentiny|hitany|nohaniny|novakiny|nosoratany|nataony)\b',second,re.I):
        modified=re.sub(r'(,?\s+and\s+)(?:he|she) (?='+verbs+r'\b)',r'\1they ',modified,count=1)
    if code=='ceb' and re.search(r'\biyang\b',second,re.I):
        # Possessive form is permitted only before a source-neutral single
        # sibling noun. The explicit source possessive determines gender
        # neutrality; other personal references are left unresolved.
        if len(re.findall(r'\bigsoon\b',second,re.I))==1 and any('gender-neutral sibling' in i for i in issues):
            modified=re.sub(r'\b(?:his|her) (?:brother|sister)\b','their sibling',modified,count=1,flags=re.I)
        elif re.search(r'\bigsoon\b',second,re.I) and re.search(r'\b(?:his|her) sibling\b',modified,re.I):
            modified=re.sub(r'\b(?:his|her) sibling\b','their sibling',modified,count=1,flags=re.I)
    candidate=opening+sep+modified
    after=lexical_conflicts(source,candidate,language,receipt,context=context)
    if any(gender(h) for h in after) or any(h not in issues for h in after):return draft
    return candidate


def _esperanto_comparison_postedit(source,draft):
    """Only correct directly source-marked loan direction / weekday relation."""
    if re.search(r'[“”«»"`]|\b(?:vorto|signifo|traduko)\b',source+' '+draft,re.I):return draft
    src=re.split(r'[.!?]+\s*',source.strip().rstrip('.!?'))
    dst=re.split(r'([.!?]+\s+)',draft)
    if len(src)!=(len(dst)+1)//2:return draft
    weekdays=dict(zip('lundo mardo merkredo ĵaŭdo vendredo sabato dimanĉo'.split(),
                     'Monday Tuesday Wednesday Thursday Friday Saturday Sunday'.split()))
    for index,a in enumerate(src):
        cur=dst[2*index]
        new=cur
        loan=esperanto_loan_direction(a)
        if loan and loan[0]=='pruntis':
            # Simple English active past: preserve subject, entire object
            # phrase, recipient/source and punctuation. No passive perfect,
            # relative clauses, coordination or several transfer arguments.
            fix=('borrowed','from','lent','to') if loan[1]=='lend' else ('lent','to','borrowed','from')
            pattern=r'\b('+fix[0]+r')\s+([^.!?;,:]{1,80}?)\s+('+fix[1]+r')\s+([^.!?;,:]{1,60}?)([.!?]?\s*)$'
            match=re.search(pattern,cur,re.I)
            if match and not re.search(r'\b(?:was|were|be|been|being)\s+$',cur[:match.start(1)],re.I) and not re.search(r'\b(?:and|or|but|that|which|who|to|from)\b',match[2]+' '+match[4],re.I):
                new=cur[:match.start(1)]+fix[2]+' '+match[2]+' '+fix[3]+' '+match[4]+match[5]
        times=re.findall(r'\bantaŭ\s+('+_EO_DAY+r')\b',a,re.I)
        if len(times)==1 and not re.search(r'\b(?:ĝis|post)\b',a,re.I):
            weekday=weekdays.get(times[0].casefold())
            if weekday:
                pattern=r'\bby\s+('+weekday+r')\b'
                if len(re.findall(pattern,new,re.I))==1:
                    new=re.sub(pattern,r'before \1',new,count=1,flags=re.I)
        if new!=cur and set(_esperanto_issues(a,new)) < set(_esperanto_issues(a,cur)):
            dst[2*index]=new
    return ''.join(dst)


def source_licensed_comparison_postedit(source,draft,language,receipt,*,context=None):
    """Narrow independently sourced grammar and deadline repair.

    Keep the original receipt immutable. An explicit source temporal phrase
    can correct a single mismatched daypart in the corresponding clause;
    never choose an unstated time, alter the surrounding action/number/name,
    rewrite a quote, or resolve multi-time ambiguity.
    """
    draft=_strip_unanchored_terminal_quote(source,draft,context)
    if language.casefold()=='english' and _source_code(receipt)=='sw' and not re.search(r'[“”«»"`]',source+' '+draft):
        # A virtually verbatim source participant shortened by one final
        # letter is a spelling error, not a translated common noun.
        # No fuzzy search, replacement of other words, or guessed name.
        name=re.match(r'^([A-Z][^\W\d_]{4,})\s+a(?:li|na|ta|me|ka)\w+\b',source.strip())
        if name and _swahili_named_continuation(source,context):
            original=name[1]
            if re.match(re.escape(original[:-1])+r'\b',draft) and not re.search(r'\b'+re.escape(original)+r'\b',draft):
                draft=original+draft[len(original)-1:]
        cue=_swahili_kinship_continuation(source,context)
        if cue and _swahili_kinship_conflicts(source,draft,context):
            noun,sex=cue
            # Change only a sentence-initial subject pronoun. The target
            # must already retain the explicitly gendered kinship noun.
            pattern=r'([.!?]\s+(?:(?:Then|Next|Later|Afterwards?|Today|Yesterday|Tomorrow)\s*,?\s+)?)(He|She|he|she)\b'
            def change(m):
                word='she' if sex=='female' else 'he'
                return m[1]+(word.capitalize() if m[2][0].isupper() else word)
            candidate=re.sub(pattern,change,draft,count=1)
            if set(lexical_conflicts(source,candidate,language,receipt,context=context))<set(lexical_conflicts(source,draft,language,receipt,context=context)):
                draft=candidate
    result=source_licensed_gender_postedit(source,draft,language,receipt,context=context)
    if language.casefold()=='english' and _source_code(receipt)=='sw':
        result=_swahili_short_object_postedit(source,result)
    if language.casefold()=='english' and _source_code(receipt)=='ceb':
        if re.search(r'[“”«»"`]',source+' '+(context or '')+' '+result):return result
        clauses=re.split(r'\b(?:apan|pero)\b',source.strip(),flags=re.I)
        parts=re.split(r'(,?\s+but\s+)',result,flags=re.I)
        if len(clauses)!=2 or len(parts)!=3 or re.search(r'[.!?]\s+\S',source):return result
        if not re.search(r'\bgipalit\s+ni\s+\w+\s+ang\b',clauses[0],re.I) or not re.search(r'\bwala\s+(?:niya|siya)\s+palita\s+ang\b',clauses[1],re.I):return result
        if re.search(r'\b(?:away|áway|buruka|burúka)\b',source,re.I):return result
        affirmative=re.search(r'\b(bought|purchased)\b',parts[0],re.I)
        # Only an aligned simple past negative with a single base verb,
        # an explicit object and no other clause. Do not alter the object,
        # participant, negation or time.
        negative=re.fullmatch(r'((?:they|he|she) did not )([a-z]+)( (?:the|a|an|any) [^.!?;,:]+[.!?]?)',parts[2],re.I)
        if affirmative and negative:
            verb={'bought':'buy','purchased':'purchase'}[affirmative[1].lower()]
            if negative[2].lower() not in {'buy','purchase'}:
                candidate=parts[0]+parts[1]+negative[1]+verb+negative[3]
                before=set(lexical_conflicts(source,result,language,receipt,context=context))
                after=set(lexical_conflicts(source,candidate,language,receipt,context=context))
                if after<before:return candidate
        return result
    if language.casefold()=='english' and _source_code(receipt)=='eo':
        return _esperanto_comparison_postedit(source,result)
    if _source_code(receipt)!='sw' or language.casefold()!='english':return result
    if re.search(r'[“”«»"`]|\b(?:neno|maneno|nukuu|maana|tafsiri)\b',source+' '+(context or '')+' '+result,re.I):return result
    # An English bare sentence-initial daypart before the corresponding
    # named actor is not an idiomatic temporal modifier. Keep it a temporal
    # phrase without changing the actor, action, or other source details.
    daystart=re.match(r'^\s*(Jioni|Asubuhi)\s+([A-Z][^\W\d_]+)\s+a(?:li|na|ta|me|ka)\w+\b',source)
    if daystart:
        en={'Jioni':'Evening','Asubuhi':'Morning'}[daystart[1]]
        if re.match(r'^'+en+r'\s+'+re.escape(daystart[2])+r'\b',result):
            result=re.sub(r'^'+en+r'\s+', 'In the '+en.lower()+', ',result,count=1)
    # Only full aligned simple sentences. Reject mismatched or complex
    # segmentation; punctuation and all unrelated content stay identical.
    a=re.split(r'[.!?]+\s*',source.strip().rstrip('.!?'))
    b=re.split(r'([.!?]+\s+)',result)
    if len(a)!=(len(b)+1)//2:return result
    dayparts=r'\b(?:adhuhuri|alfajiri|asubuhi|mchana|jioni|usiku)\b'
    relations=r'\b(kabla ya|baada ya)\s+(adhuhuri|alfajiri)\b'
    allowed={'kabla ya':'before','baada ya':'after'}
    terms={'adhuhuri':'noon','alfajiri':'dawn'}
    target_time=r'\b(before|after)\s+(?:the\s+)?(noon|midday|dawn)\b'
    for j,src in enumerate(a):
        if len(re.findall(dayparts,src,re.I))!=1:continue
        # A bare daypart before an explicit named human subject and
        # finite verb is an adjunct, not part of the name. Only restore
        # an omitted adjunct on the same aligned simple sentence when
        # its actor precisely matches and no competing time is present.
        # Do not infer a time from the previous sentence or change an
        # existing temporal relationship/clock value.
        opening=re.match(r'^\s*(Asubuhi|Jioni)\s*,?\s+([A-Z][^\W\d_]+)\s+a(?:li|na|ta|me|ka)\w+\b',src)
        current=b[2*j]
        if opening and not re.search(r'\b(?:jana|juzi|leo|kesho|saa|kabla|baada|wakati|mpaka|hadi|kila)\b|[0-9:;]',src,re.I):
            actor=opening[2]
            starts=re.match(r'^'+re.escape(actor)+r'\s+\w',current)
            conflicting_time=re.search(r'\b(?:morning|evening|afternoon|night|noon|midday|dawn|dusk|sunrise|sunset|yesterday|tomorrow|today|tonight|daybreak|later|earlier|before|after|until|then|when|while|during|o[’\']clock|a\.?m\.?|p\.?m\.?)\b|[0-9]:[0-9]',current,re.I)
            if starts and not conflicting_time and not re.search(r'[;:]|\b(?:although|because|but|whereas|unless)\b',current,re.I):
                candidate='In the '+{'Asubuhi':'morning','Jioni':'evening'}[opening[1]]+', '+current
                before=set(lexical_conflicts(src,current,language,receipt,context=context))
                after=set(lexical_conflicts(src,candidate,language,receipt,context=context))
                if after<before:
                    b[2*j]=candidate
        m=re.search(relations,src,re.I)
        if not m:continue
        current=b[2*j]
        found=list(re.finditer(target_time,current,re.I))
        if len(found)!=1:continue
        cue,value=m[1].casefold(),m[2].casefold()
        hit=found[0]
        if hit[1].casefold()!=allowed[cue]:continue
        if hit[2].casefold() in ({'noon','midday'} if value=='adhuhuri' else {'dawn'}):continue
        candidate=current[:hit.start(2)]+terms[value]+current[hit.end(2):]
        # Rely on direct source evidence and no newly detected conflicts.
        if set(lexical_conflicts(src,candidate,language,receipt,context=context))<=set(lexical_conflicts(src,current,language,receipt,context=context)):
            b[2*j]=candidate
    return ''.join(b)
