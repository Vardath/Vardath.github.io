"""Offline lexical evidence from a pinned, separately provisioned English lexicon."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import uuid
from importlib.metadata import version
from .triad_profiles import ROOT

ASSET_URL='https://github.com/globalwordnet/english-wordnet/releases/download/2024-edition/english-wordnet-2024.xml.gz'
ASSET_SHA256='e1f633b0a93758cae34ea27c44c4dad310a8af2467b155f99dd6673af697e875'
ASSET_SIZE=12912118
LEXICON='oewn:2024'
RECEIPT={'lexicon':LEXICON,'source_sha256':ASSET_SHA256,'wn':'1.1.1','license':'CC-BY-4.0'}

def folder(root=ROOT):
    return Path(root)/'runtime'/'wordnet-oewn-2024'

def configured(directory):
    if version('wn')!='1.1.1':raise RuntimeError('Unexpected Wn version')
    import wn
    wn.config.data_directory=directory
    return wn

def ready(root=ROOT):
    directory=folder(root)
    try:
        if json.loads((directory/'verified.json').read_text('utf-8'))!=RECEIPT:return False
        wn=configured(directory)
        return wn.config.database_path.is_file()
    except (OSError,ValueError,ImportError,RuntimeError):
        return False

def download(path,*,opener=None):
    from urllib.request import urlopen
    opener=opener or urlopen
    digest=hashlib.sha256();size=0
    with opener(ASSET_URL,timeout=60) as response,path.open('xb') as out:
        while True:
            block=response.read(1024*1024)
            if not block:break
            size+=len(block)
            if size>ASSET_SIZE:raise ValueError('Lexicon archive exceeds published size')
            digest.update(block);out.write(block)
    if size!=ASSET_SIZE or digest.hexdigest()!=ASSET_SHA256:
        raise ValueError('Open English WordNet archive checksum mismatch')

def prepare(root=ROOT):
    """Explicit installation only; runtime lookup never fetches external data."""
    target=folder(root)
    if ready(root):
        wn=configured(target)
        try:
            if wn.Wordnet(LEXICON).synsets('automobile'):return True
        except wn.Error:pass
        finally:
            from wn._db import clear_connections
            clear_connections()
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='wordnet-stage-',dir=target.parent) as temp:
        stage=Path(temp)
        source=stage/'english-wordnet-2024.xml.gz'
        download(source)
        data=stage/'data';data.mkdir()
        wn=configured(data)
        try:
            wn.add(source,progress_handler=None)
            dictionary=wn.Wordnet(LEXICON)
            if not dictionary.synsets('automobile'):raise ValueError('Expected lexical resource not imported')
        finally:
            from wn._db import clear_connections
            clear_connections()
        (data/'verified.json').write_text(json.dumps(RECEIPT,sort_keys=True),'utf-8')
        backup=None
        if target.exists():
            backup=target.with_name(target.name+'-previous-'+uuid.uuid4().hex)
            os.replace(target,backup)
        try:os.replace(data,target)
        except OSError:
            if backup is not None:os.replace(backup,target)
            raise
    return True

def select(words,vocabulary,lookup):
    known=set(vocabulary);out={}
    for word in sorted(set(words)-known):
        if not isinstance(word,str) or not word.isalpha():continue
        matches={lemma.casefold() for sense in lookup(word) for lemma in sense.lemmas()
                 if isinstance(lemma,str) and lemma.casefold() in known}
        if len(matches)==1:out[word]=next(iter(matches))
    return out

def suggest(words,vocabulary,root=ROOT,*,context=None):
    if not ready(root):return {}
    wn=configured(folder(root))
    try:
        lookup=wn.Wordnet(LEXICON).synsets
        baseline=select(words,vocabulary,lookup)
        remaining=[w for w in words if w not in baseline]
        if context and remaining:
            try:
                from .intelligence_word_senses import suggest as contextual
                extra=contextual(remaining,vocabulary,context,lookup)
                if isinstance(extra,dict) and all(k in remaining and isinstance(v,str) and v in vocabulary for k,v in extra.items()):
                    baseline.update(extra)
            except (ImportError,OSError,ValueError,RuntimeError,TypeError,KeyError):
                pass
        return baseline
    except (wn.Error,OSError,ValueError,TypeError):return {}

def lexical_evidence(word,root=ROOT,limit=6):
    """Reuse installed, separately verified English WordNet for sense evidence."""
    if not isinstance(word,str) or not word.strip() or len(word)>160 or not ready(root):return []
    wn=configured(folder(root))
    try:
        rows=[]
        for sense in wn.Wordnet(LEXICON).synsets(word)[:max(1,min(limit,12))]:
            definition=sense.definition()
            lemmas=[w for w in sense.lemmas() if isinstance(w,str)]
            data={"senses":[{"glosses":[definition] if definition else [],"synonyms":[{"word":w} for w in lemmas if w.casefold()!=word.casefold()],"examples":[{"text":x} for x in sense.examples() if isinstance(x,str)]}],"pos":str(sense.pos)}
            rows.append({"head":word,"data":data,"source":ASSET_URL,"revision":LEXICON,"license":RECEIPT["license"]})
        return rows
    except (wn.Error,OSError,ValueError,TypeError,AttributeError):return []


# Original, synthetic fixture (no third-party lexical content). Import and
# query through the same library, not a network download or user dictionary.
FIXTURE="""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE LexicalResource SYSTEM "http://globalwordnet.github.io/schemas/WN-LMF-1.1.dtd">
<LexicalResource xmlns:dc="https://globalwordnet.github.io/schemas/dc/">
<Lexicon id="triad-fixture" label="Triad fixture" language="en" email="fixture@example.invalid" license="https://creativecommons.org/publicdomain/zero/1.0/" version="1">
<LexicalEntry id="triad-fixture-ship-n"><Lemma writtenForm="ship" partOfSpeech="n"/><Sense id="triad-fixture-ship-s" synset="triad-fixture-1-n"/></LexicalEntry>
<LexicalEntry id="triad-fixture-vessel-n"><Lemma writtenForm="vessel" partOfSpeech="n"/><Sense id="triad-fixture-vessel-s" synset="triad-fixture-1-n"/></LexicalEntry>
<LexicalEntry id="triad-fixture-craft-n"><Lemma writtenForm="craft" partOfSpeech="n"/><Sense id="triad-fixture-craft-s" synset="triad-fixture-1-n"/></LexicalEntry>
<Synset id="triad-fixture-1-n" ili="in" partOfSpeech="n" members="triad-fixture-ship-s triad-fixture-vessel-s triad-fixture-craft-s"><Definition>synthetic vessel example</Definition></Synset>
</Lexicon>
</LexicalResource>
"""

def smoke():
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        source=root/'fixture.xml';source.write_text(FIXTURE,'utf-8')
        wn=configured(root/'db')
        try:
            wn.add(source,progress_handler=None)
            lookup=wn.Wordnet('triad-fixture:1').synsets
            assert select(['vessel'],['ship','document'],lookup)=={'vessel':'ship'}
            assert select(['vessel'],['ship','craft'],lookup)=={}
            assert select(['ship'],['ship','vessel'],lookup)=={}
        finally:
            from wn._db import clear_connections
            clear_connections()
            wn.config.data_directory=folder()
    if ready():
        wn=configured(folder())
        assert wn.Wordnet(LEXICON).synsets('automobile')
