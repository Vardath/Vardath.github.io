"""Complete published Icelandic idiom and pronunciation archives (CC BY 4.0).
Original ZIPs and notices are preserved. Indexed examples are evidence, not
instructions or proof of a translation. Dialect tables overlap intentionally.
"""
import csv, io, json, re, zipfile
from contextlib import closing
from .translation_reference_db import key

IDIOMS="is-idioms-2209"
PRON="is-pronunciation-111"
URLS={
    "idioms.zip":"https://repository.clarin.is/repository/xmlui/bitstream/handle/20.500.12537/275/Idiomatic_expressions2209.zip?isAllowed=y&sequence=3",
    "pron.zip":"https://repository.clarin.is/repository/xmlui/bitstream/handle/20.500.12537/331/iceprondict-1.1.1.zip?isAllowed=y&sequence=3",
}
LICENSE="CC BY 4.0"
IDIOM_FIELDS=("Source idiom","Target idiom","Source sense","Target sense","Source idiomatic example","Target idiomatic example","Source sense example","Target sense example","Keywords")

def rows(z,name):
    with z.open(name) as f:
        yield from csv.reader(io.TextIOWrapper(f,encoding="utf-8-sig",newline=""),delimiter="\t",quoting=csv.QUOTE_MINIMAL if name.endswith("complete.csv") else csv.QUOTE_NONE)

def norm(text):
    return key(" ".join(re.findall(r"[^\W_]+(?:['’][^\W_]+)*",text,re.UNICODE)))

def entries(path,fmt):
    with zipfile.ZipFile(path) as z:
        if fmt=="is-idioms":
            r=rows(z,"Idiomatic_expressions.tsv")
            if tuple(next(r))!=IDIOM_FIELDS:raise ValueError("Changed idiom columns")
            for i,line in enumerate(r,1):
                if len(line)!=9:raise ValueError("Invalid idiom row")
                d=dict(zip(IDIOM_FIELDS,line));aliases=set()
                for field,lang in ((IDIOM_FIELDS[0],"is"),(IDIOM_FIELDS[1],"en"),(IDIOM_FIELDS[4],"is"),(IDIOM_FIELDS[5],"en")):
                    for phrase in d[field].split("|"):
                        exact=norm(phrase)
                        if exact:aliases.add(lang+":exact:"+exact)
                        if "<" in phrase:
                            core=norm(re.sub(r"<[^>]+>"," ",phrase))
                            if len(core.split())>=2:aliases.add(lang+":core:"+core)
                for term in d["Keywords"].split("|"):
                    if norm(term):aliases.add("is:keyword:"+norm(term))
                yield line[0],aliases,{"fields":d,"source_row":i,"advisory_only":True},json.dumps(line,ensure_ascii=False).encode()
        elif fmt=="is-pronunciation":
            prefix="iceprondict-1.1.1/"
            mapping={a:b for a,b,_ in rows(z,prefix+"sampa_ipa_single.tsv")}
            for i,(a,b,c) in enumerate(rows(z,prefix+"sampa_ipa_single.tsv"),1):
                yield a,{"symbol:"+a},{"sampa":a,"ipa":b,"publisher_symbol":c,"table":"sampa_ipa_single.tsv","source_row":i},json.dumps([a,b,c],ensure_ascii=False).encode()
            names=sorted(n for n in z.namelist() if n.startswith(prefix+"dictionaries/") and n.endswith(".csv"))
            if len(names)!=8 or len(mapping)!=58:raise ValueError("Changed pronunciation tables")
            for name in names:
                table=name.rsplit("/",1)[-1];r=rows(z,name)
                if table=="ice_pron_dict_complete.csv":
                    fields=next(r)
                    if fields[:2]!=["WORD","SAMPA"] or len(fields)!=10:raise ValueError("Changed complete pronunciation columns")
                else:fields=["WORD","SAMPA"]+(["PRON_VARIANT"] if table.endswith("_small.csv") else [])
                for i,line in enumerate(r,1):
                    if table=="ice_pron_dict_complete.csv" and len(line)>len(fields):line=line[:9]+["\t".join(line[9:])]
                    if len(line)!=len(fields):raise ValueError("Invalid pronunciation row "+table+" "+str(i))
                    d=dict(zip(fields,line));tokens=d["SAMPA"].split()
                    ipa="".join(mapping[x] for x in tokens) if all(x in mapping for x in tokens) else None
                    yield d["WORD"],{"word:"+d["WORD"]},{"word":d["WORD"],"ipa":ipa,"sampa":d["SAMPA"],"fields":d,"table":table,"source_row":i},json.dumps(line,ensure_ascii=False).encode()
        else:raise ValueError("Unknown Icelandic archive")

def lookup(language,text,root,category="senses",limit=8,keywords=False):
    from .translation_reference_classical import _open,sources
    lang={"icelandic":"is","isl":"is","ice":"is","english":"en","eng":"en"}.get(key(language),key(language))
    if lang not in ("is","en") or not isinstance(text,str) or not text.strip() or limit<1:return []
    name=PRON if category=="sounds" else IDIOMS
    if name not in sources() or (name==PRON and lang!="is"):return []
    q=norm(text[:300]);terms=[]
    if name==PRON:
        terms=["word:"+key(text.strip())]
    else:
        words=q.split()
        if not words:return []
        terms=[lang+":exact:"+q]
        for n in range(min(12,len(words)),1,-1):
            for i in range(len(words)-n+1):
                phrase=" ".join(words[i:i+n])
                terms.extend([lang+":exact:"+phrase,lang+":core:"+phrase])
        if keywords and lang=="is":terms.extend("is:keyword:"+w for w in words)
    db=_open(name,root)
    if db is None:return []
    result=[];seen=set();spec=sources()[name];limit=min(20,limit)
    with closing(db):
        for term in dict.fromkeys(terms):
            for i,body in db.execute("SELECT e.id,e.gloss FROM forms f JOIN entries e ON f.id=e.id WHERE f.term=? ORDER BY e.id LIMIT ?",(key(term),limit)):
                if i in seen:continue
                seen.add(i);result.append({**json.loads(body),"match":term,"source":spec["citation"],"license":LICENSE,"revision":spec["revision"]})
                if len(result)>=limit:return result
    return result

def hint(language,text,root,max_chars=900,category="senses",keywords=False):
    prefix=" Local published Icelandic idiom examples (only contextual candidates; do not copy example names) or pronunciations, CC BY 4.0: "
    result=[]
    for row in lookup(language,text,root,category=category,keywords=keywords):
        compact={k:v for k,v in row.items() if k in {"fields","ipa","sampa","word","table","match","source_row"}}
        proposal=result+[compact]
        if len(prefix+json.dumps(proposal,ensure_ascii=False,separators=(",",":")))>max_chars:continue
        result=proposal
    return prefix+json.dumps(result,ensure_ascii=False,separators=(",",":"))+" " if result else ""
