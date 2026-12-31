"""Complete NICT ALT parallel text archive, source-ID alignment only.

Do not join by line order. Preserve malformed, blank, duplicate and tokenized
source records but exclude them from automatic alignment/retrieval. The
publisher's treebanks (different NC licenses) are not imported.
"""
from collections import Counter
from contextlib import closing
import json, re, unicodedata,zipfile
NAME="asian-language-treebank"
FILES={"bg":"bn","en":"en","en_tok":"en-tokenized","fil":"fil","hi":"hi","id":"id",
       "ja":"ja","khm":"km","lo":"lo","ms":"ms","my":"my","th":"th","vi":"vi","zh":"zh"}
ID=re.compile(r"SNT\.(\d+)\.\d+(?:-\d+)?")
PREFIX="ALT-Parallel-Corpus-20191206/"
CODES={"ben":"bn","tgl":"fil","tl":"fil","khm":"km","mya":"my","bur":"my","zho":"zh","cmn":"zh",
       "zh-cn":"zh","zh-hans":"zh","jpn":"ja","tha":"th","lao":"lo","msa":"ms","ind":"id","vie":"vi","hin":"hi"}

def code(lang):return CODES.get(lang,lang)

def _tokens(text,lang):
    from .translation_reference_parallel import _tokens as normal_tokens
    if lang not in {"my","th","km","lo","zh","ja"}:return normal_tokens(text,lang)
    text=unicodedata.normalize("NFC",text[:2000].casefold())
    runs=[];word=""
    for ch in text:
        if unicodedata.category(ch)[0] in "LM":word+=ch
        elif word:runs.append(word);word=""
    if word:runs.append(word)
    n=2 if lang in {"zh","ja"} else 3
    return {word[i:i+n] for word in runs for i in range(len(word)-n+1)}

def entries(path):
    with zipfile.ZipFile(path) as z:
        names=set(z.namelist())
        expected={PREFIX+"data_"+x+".txt" for x in FILES}|{PREFIX,PREFIX+"URL.txt",PREFIX+"README.txt",PREFIX+"ChangeLog.txt",PREFIX+"ALT-O-COCOSDA.pdf"}
        if names!=expected or len(z.infolist())!=len(expected):raise ValueError("Unexpected ALT archive")
        if any(i.file_size>12000000 for i in z.infolist()):raise ValueError("Oversized ALT archive member")
        notice=z.read(PREFIX+"README.txt").decode("utf-8-sig")
        if "Creative Commons Attribution 4.0" not in notice or "Creative Commons Attribution 2.5" not in notice:raise ValueError("Missing ALT source license")
        urls={}
        for raw in z.read(PREFIX+"URL.txt").decode("utf-8-sig").splitlines():
            ident,sep,url=raw.partition("\t")
            if not re.fullmatch(r"URL\.\d+",ident) or not sep or ident in urls:raise ValueError("Invalid ALT article reference")
            urls[ident]=url
        for file,lang in FILES.items():
            rows=[(n,raw,*raw.partition("\t")) for n,raw in enumerate(z.read(PREFIX+"data_"+file+".txt").decode("utf-8-sig").splitlines(),1)]
            counts=Counter(row[2] for row in rows)
            for n,raw,ident,sep,body in rows:
                found=ID.fullmatch(ident);url=urls.get("URL."+found[1],"") if found else ""
                flags=[]
                if not found or not sep:flags.append("malformed_identifier")
                if counts[ident]>1:flags.append("duplicate_identifier")
                if not body.strip():flags.append("empty_text")
                if found and not url:flags.append("missing_article_reference")
                if lang=="en-tokenized":flags.append("tokenized_duplicate_layer")
                usable=not flags
                detail={"language":lang,"source_id":ident,"line":n,"article_url":url,"source_text":body,
                        "flags":flags,"usable":usable,"glosses":[],
                        "mentions":[("alt-id:"+lang+":"+ident,0)] if usable else []}
                # Index contextual tokens only on usable rows.
                yield ident or str(n),{lang+":"+t for t in _tokens(body,lang)} if usable else set(),detail,raw.encode("utf8")

def _numbers(text):
    # Normalize non-ASCII decimal digits but conservatively compare explicit
    # digit sequences; spelled-out quantities are intentionally not inferred.
    s="".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)
    return Counter(re.findall(r"\d+",s))

def examples(source_code,target_code,source,root,limit=3):
    from .translation_reference_classical import _open,sources
    from .translation_reference_parallel import _normal
    a,b=map(code,(source_code,target_code))
    if a==b or a not in FILES.values() or b not in FILES.values() or "en-tokenized" in (a,b) or NAME not in sources():return []
    q=set(sorted(_tokens(source[:1200],a))[:80])
    if len(q)<2:return []
    db=_open(NAME,root)
    if db is None:return []
    spec=sources()[NAME];ranked=[]
    with closing(db):
        candidates=Counter()
        for tok in sorted(q):
            ids=db.execute("SELECT id FROM forms WHERE term=? ORDER BY id LIMIT 1200",(a+":"+tok,)).fetchall()
            if len(ids)<1200:candidates.update(i for i, in ids)
        for i,count in sorted(candidates.items(),key=lambda item:(-item[1],item[0]))[:100]:
            if count<2:continue
            first=json.loads(db.execute("SELECT gloss FROM entries WHERE id=?",(i,)).fetchone()[0])
            other=db.execute("SELECT e.gloss FROM mentions m JOIN entries e ON e.id=m.id WHERE m.term=?",("alt-id:"+b+":"+first["source_id"],)).fetchall()
            if len(other)!=1:continue
            second=json.loads(other[0][0])
            left,right=first["source_text"],second["source_text"]
            if not first["usable"] or not second["usable"] or _normal(left)==_normal(source) or len(left)+len(right)>400 or _numbers(left)!=_numbers(right):continue
            t=_tokens(left,a);overlap=len(q&t);score=overlap/max(1,len(q|t))
            if overlap<2 or score<0.16:continue
            ranked.append((score,overlap,i,{"source":left,"target":right,"source_id":first["source_id"],
                "article_url":first["article_url"],"provider":"NICT ALT","revision":spec["revision"],"license":spec["license"]}))
    ranked.sort(key=lambda row:(-row[0],-row[1],row[2]))
    return [row[3] for row in ranked[:max(0,min(limit,5))]]
