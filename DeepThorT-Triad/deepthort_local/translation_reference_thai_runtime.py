"""Offline pinned Thai tokenization and source-reference aids, not translation."""
from importlib.metadata import version, PackageNotFoundError
import os, json, sqlite3
VERSION='5.4.0'

def ready():
    try:return version('pythainlp')==VERSION
    except PackageNotFoundError:return False

def _offline():
    # The reviewed package supports built-in data in read-only/offline mode.
    os.environ['PYTHAINLP_OFFLINE']='1'
    os.environ['PYTHAINLP_READ_ONLY']='1'
    os.environ['PYTHAINLP_ALLOW_UNSAFE_PICKLE']='0'
    if version('pythainlp')!=VERSION:raise ValueError('Pinned Thai reference dependency unavailable')

def tokenize(text):
    try:
        _offline()
        from pythainlp.tokenize import word_tokenize
        return word_tokenize(text,engine='newmm',keep_whitespace=False)
    except (PackageNotFoundError,ImportError,OSError,ValueError):
        return None

def verify():
    _offline()
    from pythainlp.corpus import thai_words,thai_family_names,thai_female_names,thai_male_names
    if tuple(map(lambda f:len(f()),(thai_words,thai_family_names,thai_female_names,thai_male_names)))!=(62106,9836,5098,7124):
        raise ValueError('Thai built-in corpus coverage differs from reviewed pin')
    if tokenize('อย่าเปิดหน้าต่างก่อนฝนหยุด')!=['อย่า','เปิด','หน้าต่าง','ก่อน','ฝน','หยุด']:
        raise ValueError('Thai tokenization probe failed')
    data=coverage()
    if (data.get('wordnet_links'),data.get('wordnet_words'),data.get('wordnet_synsets'))!=(91073,78101,72208):raise ValueError('Thai WordNet source coverage differs from reviewed pin')
    return True

def grammar_hint(code,text,max_chars=650):
    if code!='th' or max_chars<150:return ''
    tokens=tokenize(text[:500])
    if not tokens:return ''
    try:
        from pythainlp.tag import pos_tag
        result=pos_tag(tokens,engine='perceptron',corpus='tud')
    except (ImportError,OSError,ValueError):return ''
    prefix=' Local PyThaiNLP 5.4.0 TUD part-of-speech estimates (fallible source analysis, not names or translation): '
    rows=[]
    for word,tag in result:
        row=[word,tag]
        if len(prefix)+len(json.dumps(rows+[row],ensure_ascii=False))+2>max_chars:break
        rows.append(row)
    return prefix+json.dumps(rows,ensure_ascii=False)+'. ' if rows else ''

def _wordnet():
    import sqlite3
    from pathlib import Path
    from importlib.resources import files
    _offline()
    path=Path(str(files('pythainlp.corpus').joinpath('wordnet_th.db')))
    from .translation_reference_db import linked
    if not path.is_file() or linked(path):raise ValueError('Thai WordNet file unavailable')
    db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    db.execute('PRAGMA trusted_schema=OFF')
    return db

def coverage():
    from contextlib import closing
    try:
        _offline()
        from pythainlp.corpus import thai_words,thai_family_names,thai_female_names,thai_male_names
        with closing(_wordnet()) as db:
            links,words,synsets=db.execute('SELECT COUNT(*),COUNT(DISTINCT li),COUNT(DISTINCT synsetid) FROM word_synset').fetchone()
        return {'installed':True,'word_list':len(thai_words()),'family_names':len(thai_family_names()),'female_names':len(thai_female_names()),'male_names':len(thai_male_names()),'wordnet_links':links,'wordnet_words':words,'wordnet_synsets':synsets}
    except (PackageNotFoundError,ImportError,OSError,ValueError,sqlite3.Error):return {'installed':False}

def lexical_hint(code,term,category,max_chars=650):
    if code!='th' or category not in {'senses','synonyms'} or not term or len(term)>100 or max_chars<150:return ''
    from contextlib import closing
    try:
        _offline()
        from pythainlp.corpus import thai_words,thai_family_names,thai_female_names,thai_male_names
        evidence=[]
        if category=='senses':
            labels=[name for name,items in [('word_list',thai_words()),('family_name_list',thai_family_names()),('female_given_name_list',thai_female_names()),('male_given_name_list',thai_male_names())] if term in items]
            if labels:evidence.append({'term':term,'attested_in':labels,'not_contextual_name_identification':True})
        with closing(_wordnet()) as db:
            synsets=db.execute('SELECT synsetid FROM word_synset WHERE li=? ORDER BY synsetid LIMIT 8',(term,)).fetchall()
            for sid, in synsets:
                words=[row[0] for row in db.execute('SELECT li FROM word_synset WHERE synsetid=? AND li<>? ORDER BY li LIMIT 12',(sid,term))]
                if words:evidence.append({'term':term,'synset':sid,'possible_same_sense_members':words})
    except (PackageNotFoundError,ImportError,OSError,ValueError,sqlite3.Error):return ''
    prefix=' Local Thai WordNet (NICT copyright 2011) and PyThaiNLP word/name lists; possible source senses, not contextual translation: '
    while evidence:
        result=prefix+json.dumps(evidence,ensure_ascii=False)+'. '
        if len(result)<=max_chars:return result
        evidence.pop()
    return ''
