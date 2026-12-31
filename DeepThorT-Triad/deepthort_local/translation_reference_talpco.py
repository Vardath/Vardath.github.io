"""Full TUFS TALPCo aligned text and independently annotated interpersonal features."""
from collections import Counter, defaultdict
from contextlib import closing
import csv, io, json, re, unicodedata, zipfile
from .translation_reference_alt import _tokens as script_tokens, _numbers
NAME="tufs-asian-parallel"
PREFIX="TALPCo-eb4746249830e2c0a8b192a464a74616da3e0453/"
FILES={"eng":"en","eng-US":"en-us","ind":"id","jav":"jv","jpn":"ja","kor":"ko","myn":"my","tha":"th","vie":"vi","zsm":"ms"}
CODES={"eng":"en","en-gb":"en","en-au":"en","en-us":"en-us","ind":"id","jav":"jv","jpn":"ja","kor":"ko","mya":"my","myn":"my","bur":"my","tha":"th","vie":"vi","zsm":"ms","msa":"ms"}
FEATURES=("gender","marital_status","honour","age","social_status","role","group","formality","number")
def code(lang):return CODES.get(lang.lower(),lang.lower())
def tokens(text,lang):return script_tokens(text,"en" if lang=="en-us" else lang)

def _features(cells):
    if len(cells)!=len(FEATURES):raise ValueError("Unexpected TALPCo interpersonal annotation columns")
    return {k:v for k,v in zip(FEATURES,cells) if v}

def _annotations(z,stem,raw_by_id):
    ann=defaultdict(dict);known=set(raw_by_id);names=set(z.namelist())
    for suffix,key in (("-IPSpkr.csv","speaker"),("-IPAddr.csv","addressee")):
        if stem+suffix not in names:continue
        seen=set()
        for row in csv.reader(io.StringIO(z.read(stem+suffix).decode("utf-8-sig"))):
            if not row or row[0] not in known or row[0] in seen:raise ValueError("Unexpected TALPCo participant annotation ID")
            seen.add(row[0]);features=_features(row[1:])
            if features:ann[row[0]][key]=features
        if seen!=known:raise ValueError("Incomplete TALPCo participant annotations")
    if stem+"-IPLex.csv" in names:
        current=None;seen=set()
        for row in csv.reader(io.StringIO(z.read(stem+"-IPLex.csv").decode("utf-8-sig"))):
            if len(row)!=11:raise ValueError("Unexpected TALPCo lexical annotation width")
            if current is None:
                if row[0] not in known or row[0] in seen:raise ValueError("Unexpected TALPCo lexical annotation ID")
                current=row[0];seen.add(current);continue
            if row[0]=="<EOS>":current=None;continue
            if not row[0].isdigit():raise ValueError("Unexpected TALPCo token index")
            features=_features(row[2:])
            if features:ann[current].setdefault("lexical",[]).append({"token_index":int(row[0]),"token":row[1],**features})
        if current is not None or seen!=known:raise ValueError("Incomplete TALPCo lexical annotations")
    if stem+"-prosub.jsonl" in names:
        seen=set()
        for raw in z.read(stem+"-prosub.jsonl").decode("utf-8-sig").splitlines():
            try:record=json.loads(raw)
            except json.JSONDecodeError:
                # The publisher has a small number of unescaped quotes.
                # Identify by explicit source ID only; do not repair spans.
                match=re.match(r'^\{"id":\d+,"text":"(\d+)\\t',raw)
                if not match or match[1] not in known or match[1] in seen:raise ValueError("Unidentifiable TALPCo malformed pronoun row")
                seen.add(match[1]);ann[match[1]]["pronoun_malformed_json"]=True;continue
            ident,sep,body=record["text"].partition("\t");ident=ident.strip()
            if not sep or ident not in known or ident in seen:raise ValueError("Unexpected TALPCo pronoun annotation ID")
            seen.add(ident)
            # Do not apply character spans to a different text. Keep raw
            # source annotations in the source zip even when this check fails.
            if unicodedata.normalize("NFC",body)!=unicodedata.normalize("NFC",raw_by_id[ident]):
                ann[ident]["pronoun_text_mismatch"]=True;continue
            if record["label"]:ann[ident]["pronoun_spans"]=record["label"]
        if seen!=known:raise ValueError("Incomplete TALPCo pronoun annotations")
    return ann

def entries(path):
    with zipfile.ZipFile(path) as z:
        members=z.infolist();names=set(z.namelist())
        if len(members)!=len(names) or any(not i.filename.startswith(PREFIX) or i.file_size>3000000 for i in members):raise ValueError("Unexpected TALPCo archive")
        notice=z.read(PREFIX+"readme.md").decode("utf-8-sig")
        if "Creative Commons Attribution 4.0 International (CC BY 4.0)" not in notice:raise ValueError("Missing TALPCo source license")
        common_ids=None
        for file,lang in FILES.items():
            stem=PREFIX+("eng" if file=="eng-US" else file)+"/data_"+file
            raws=z.read(stem+".txt").decode("utf-8-sig").splitlines()
            by_id={}
            for raw in raws:
                ident,sep,body=raw.partition("\t");ident=ident.strip()
                if not sep or not ident.isdecimal() or ident in by_id or not body.strip():raise ValueError("Invalid TALPCo sentence ID")
                by_id[ident]=body
            if common_ids is None:common_ids=set(by_id)
            if common_ids!=set(by_id):raise ValueError("Incomplete TALPCo alignment")
            annotations=_annotations(z,stem,by_id)
            for n,(ident,body) in enumerate(by_id.items(),1):
                detail={"language":lang,"source_id":ident,"line":n,"source_text":body,"annotations":annotations.get(ident,{}),"glosses":[],"usable":True,
                        "mentions":[("tal-id:"+lang+":"+ident,0)]}
                yield ident,{lang+":"+t for t in tokens(body,lang)},detail,raws[n-1].encode("utf8")

def examples(source_code,target_code,source,root,limit=3):
    from .translation_reference_classical import _open,sources
    from .translation_reference_parallel import _normal
    a,b=map(code,(source_code,target_code))
    if a==b or a not in FILES.values() or b not in FILES.values() or NAME not in sources():return []
    q=set(sorted(tokens(source[:1200],a))[:80])
    if len(q)<2:return []
    db=_open(NAME,root)
    if db is None:return []
    ranked=[];spec=sources()[NAME]
    with closing(db):
        candidates=Counter()
        for tok in sorted(q):
            hits=db.execute("SELECT id FROM forms WHERE term=? ORDER BY id LIMIT 1000",(a+":"+tok,)).fetchall()
            if len(hits)<1000:candidates.update(i for i, in hits)
        for i,count in sorted(candidates.items(),key=lambda item:(-item[1],item[0]))[:100]:
            if count<2:continue
            first=json.loads(db.execute("SELECT gloss FROM entries WHERE id=?",(i,)).fetchone()[0])
            other=db.execute("SELECT e.gloss FROM mentions m JOIN entries e ON e.id=m.id WHERE m.term=?",("tal-id:"+b+":"+first["source_id"],)).fetchall()
            if len(other)!=1:continue
            second=json.loads(other[0][0])
            left,right=first["source_text"],second["source_text"]
            if _normal(left)==_normal(source) or len(left)+len(right)>400 or _numbers(left)!=_numbers(right):continue
            t=tokens(left,a);overlap=len(q&t);score=overlap/max(1,len(q|t))
            if overlap<2 or score<0.16:continue
            row={"source":left,"target":right,"source_id":first["source_id"],"provider":"TUFS TALPCo","revision":spec["revision"],"license":spec["license"]}
            for label,obj in (("source_context",first),("target_context",second)):
                relevant={k:v for k,v in obj["annotations"].items() if k in ("speaker","addressee","lexical")}
                if relevant and len(json.dumps(relevant,ensure_ascii=False))<180:row[label]=relevant
            ranked.append((score,overlap,i,row))
    ranked.sort(key=lambda r:(-r[0],-r[1],r[2]))
    return [r[3] for r in ranked[:max(0,min(limit,5))]]
