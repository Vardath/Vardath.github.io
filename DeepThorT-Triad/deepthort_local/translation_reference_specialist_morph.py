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
