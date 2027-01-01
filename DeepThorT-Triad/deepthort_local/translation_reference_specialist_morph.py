"""Bounded attested source-form evidence for specialist models, not a parser."""
import re
from deepthort_local import translation_reference_db as db

_WORD = re.compile(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*", re.UNICODE)
_FEATURES = {"V":"verb","FIN":"finite","IND":"indicative","PST":"past",
             "PRES":"present","FUT":"future","PRF":"perfect","PFV":"perfective",
             "IPFV":"imperfective","NEG":"negative","POS":"positive",
             "SG":"singular","PL":"plural","1":"first person","2":"second person",
             "3":"third person","IMP":"imperative","SBJV":"subjunctive",
             "INF":"infinitive","PTCP":"participle","PASS":"passive","ACT":"active"}

def attested_verb_candidates(source, src, dst, *, root=db.ROOT):
    if not isinstance(source, str) or not 0 < len(source) <= 2600 or not src or src==dst:
        return ()
    if not any(p.get("code")==src and p.get("kind")=="unimorph" for p in db.packs().values()):
        return ()
    tokens=list(dict.fromkeys(t for t in _WORD.findall(source) if len(t)>=4 and t.islower()))[:24]
    out=[]
    for token in tokens:
        rows=db.lookup(src,token,root,20,category="morphology")
        if len(rows)>=20:continue  # do not silently truncate competing analyses
        analyses=[]
        rejected=False
        for row in rows:
            analysis=row.get("data",{}).get("morphology",{})
            lemma,form,features=(analysis.get(k) for k in ("lemma","form","features"))
            if not isinstance(form,str) or db.key(form)!=db.key(token):continue
            if not (isinstance(lemma,str) and 1<=len(lemma)<=60 and _WORD.fullmatch(lemma)
                    and isinstance(form,str) and db.key(form)==db.key(token)
                    and isinstance(features,str) and len(features)<=120 and re.fullmatch(r"[A-Z0-9_;:\-]+",features)):
                rejected=True;break
            if analysis.get("annotation_kind"):rejected=True;break  # not a paradigm
            tags=features.split(";")
            analyses.append((lemma,features,tuple(_FEATURES[tag] for tag in tags if tag in _FEATURES),
                             row["source"],row["revision"],row["license"]))
        analyses=list(dict.fromkeys(analyses))
        if rejected or not analyses or len(analyses)>3 or not all("V" in a[1].split(";") for a in analyses):continue
        out.append((token,tuple(analyses)))
        if len(out)>=3:break
    return tuple(out)


def contextual_verb_evidence(source, src, dst, *, root=db.ROOT):
    """Format attested analyses as advisory evidence; no semantic inference."""
    rows=[]
    for token, analyses in attested_verb_candidates(source,src,dst,root=root):
        detail=" OR ".join(lemma+" ("+tags+"; "+", ".join(words)+")" for lemma,tags,words,*_ in analyses)
        # Keep all competing readings intact; never truncate to a single one.
        if len(detail)>520:continue
        provenance=tuple(dict.fromkeys(tuple(a[3:]) for a in analyses))
        rows.append(("attested-morphology",token,detail,tuple(x[0] for x in provenance),tuple(x[1] for x in provenance),tuple(x[2] for x in provenance)))
    return tuple(rows)

# Swahili finite affirmative and past negative morphology: subject + tense/aspect + optional
# object + verb stem. Segmentation is a hypothesis, never a translation.
# Source: University of Georgia, Kiswahili grammar; Dimitriadis (1999).
_SW_FINITE = re.compile(r"^(ni|tu|wa|u|a|m)(li|na|ta|me|ka)([^\W\d_]{3,})$")
# Negative past: si-/hu-/ha- subject series plus -ku-.
_SW_NEG_PAST = re.compile(r"^(si|hu|ha|hatu|ham|hawa)ku([^\W\d_]{2,})$")
_SW_OBJECTS = ("wa","ki","vi","zi","ni","tu","ku","mu","li","ya","m","u","i")

def swahili_lexical_context(source, *, root=db.ROOT):
    """Retrieve actual indexed English lexical senses, including possible
    finite stem analyses. Never guess a name, replace text, or choose a sense.
    """
    if not isinstance(source,str) or not 0<len(source)<=2600:
        return ()
    from pathlib import Path
    if not Path(root).is_dir():return ()
    tokens=list(dict.fromkeys(_WORD.findall(source)))[:18]
    cache={}
    def lookup(form,pos):
        k=(form,pos)
        if k in cache:return cache[k]
        result=[]
        for row in db.lookup("sw",form,root,limit=8):
            data=row.get("data",{})
            if db.key(row.get("head",""))!=db.key(form) or data.get("pos") not in pos:
                continue
            if data.get("word") and db.key(data["word"])!=db.key(form):continue
            senses=[]
            for sense in data.get("senses",[]):
                if not isinstance(sense,dict) or sense.get("alt_of"):continue
                tags=set(sense.get("tags") or ())
                if sense.get("form_of") and not (data.get("pos")=="noun" and "plural" in tags):
                    # Derived verb headwords can bear distinct lexical meanings
                    # (e.g. reversive or applicative), unlike bare inflections.
                    # Retain only an explicitly glossed derivational relation.
                    derivational=tags & {"conversive","reversive","applicative","causative","reciprocal","stative","passive"}
                    if data.get("pos")!="verb" or not derivational or not any(
                        isinstance(ref,dict) and isinstance(ref.get("extra"),str) and ref["extra"].strip()
                        for ref in sense.get("form_of",[])):
                        continue
                for gloss in sense.get("glosses",[]):
                    if isinstance(gloss,str) and 0<len(gloss)<=180 and db.key(gloss)!=db.key(form) and not any(c in gloss for c in "\n\r<>[]{}"):
                        qualifier=sorted(tags & {"euphemistic","figuratively","figurative","archaic","obsolete","rare","slang","derogatory"})
                        senses.append(gloss + (" ("+", ".join(qualifier)+")" if qualifier else ""))
            senses=list(dict.fromkeys(senses))
            if not senses or len(senses)>5:continue
            detail=" OR ".join(senses)
            if len(detail)>480:continue
            result.append((form,data["pos"],detail,row["source"],row["revision"],row["license"]))
        cache[k]=tuple(dict.fromkeys(result))
        return cache[k]
    rows=[]
    for token in tokens:
        form=token.casefold()
        finite=_SW_FINITE.fullmatch(form)
        negative=_SW_NEG_PAST.fullmatch(form)
        choices=[]
        if finite or negative:
            rest=negative[2] if negative else finite[3]
            # Keep competing stems, including the unstripped form. A
            # preceding string that resembles concord may be part of a root.
            stems=list(dict.fromkeys([rest]+[rest[len(obj):] for obj in _SW_OBJECTS if rest.startswith(obj) and len(rest)-len(obj)>=2]))
            for stem in stems:
                for variant in (stem,"-"+stem):
                    choices.extend(lookup(variant,("verb",)))
            kind="possible-finite-stem"
        elif token.islower() and len(form)>=4:
            choices.extend(lookup(form,("noun","verb","adj","adv")))
            kind="exact-lexical-senses"
        else:continue
        choices=list(dict.fromkeys(choices))
        if not choices or len(choices)>4:continue
        detail=" OR ".join(f"{stem} ({pos}): {gloss}" for stem,pos,gloss,*_ in choices)
        if negative:detail="Possible past negative predicate; "+detail
        if len(detail)>600:continue
        evidence=tuple(dict.fromkeys(tuple(a[3:]) for a in choices))
        rows.append((kind,token,detail,tuple(x[0] for x in evidence),tuple(x[1] for x in evidence),tuple(x[2] for x in evidence)))
    # A noun list early in a passage must not crowd out a later predicate.
    # Keep the same context budget and restore original source order.
    selected=sorted(range(len(rows)),key=lambda i: (rows[i][0]!="possible-finite-stem",i))[:4]
    return tuple(rows[i] for i in sorted(selected))
