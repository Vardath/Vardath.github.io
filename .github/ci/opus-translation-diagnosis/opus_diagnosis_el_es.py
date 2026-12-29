"""Standalone data-only publisher-model diagnosis; not Cobble acceptance."""
import argparse,hashlib,json,re,shutil,tempfile,urllib.request,zipfile
from pathlib import Path
from importlib.metadata import version
from types import SimpleNamespace
CASES=(SimpleNamespace(id=33,source_language='Greek',target='English',source='Ο Νίκος έβαλε έξι ποτήρια στο ντουλάπι. Δεν έκλεισε το παράθυρο.'),
SimpleNamespace(id=20,source_language='Spanish',target='English',source='«Te esperaré en la cocina al caer la noche», escribió Inés a Mara. La carta mencionaba 31 velas blancas, pero no prometía hacer la entrega. En la nota al pie, el número 325 indicaba la fecha de registro, no una cantidad.'))
SPECS={33:('ell-eng','opus-2021-02-18','Tatoeba-MT-models'),20:('spa-eng','opus-2021-02-19','Tatoeba-MT-models')}
LIMIT=350_000_000
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def diag(case_id,out):
 import yaml,numpy as np,ctranslate2,sentencepiece as sp
 from ctranslate2.converters import OpusMTConverter
 case=next(c for c in CASES if c.id==case_id);pair,stamp,repo=SPECS[case_id]
 url=f'https://object.pouta.csc.fi/{repo}/{pair}/{stamp}.zip'
 receipt={'case':case_id,'source_language':case.source_language,'target':case.target,'source':case.source,'source_sha256':hashlib.sha256(case.source.encode()).hexdigest(),'url':url,'pair':pair,'scope':'raw translation candidate diagnosis only','semantic_cases_verified':0,'runtime':{n:version(n) for n in ('ctranslate2','sentencepiece','numpy','PyYAML')}}
 try:
  with tempfile.TemporaryDirectory(prefix='opus-test-') as work:
   w=Path(work);archive=w/'archive.zip';raw=w/'raw';raw.mkdir();model=w/'converted'
   with urllib.request.urlopen(url,timeout=90) as src,archive.open('xb') as dst:
    if src.geturl()!=url:raise ValueError('Unexpected archive redirect')
    total=0
    while block:=src.read(1024*1024):
     total+=len(block)
     if total>LIMIT:raise ValueError('Oversize archive')
     dst.write(block)
   receipt['archive_sha256']=sha(archive);receipt['archive_bytes']=archive.stat().st_size
   with zipfile.ZipFile(archive) as z:
    names=z.namelist()
    if len(set(names))!=len(names):raise ValueError('Duplicate archive members')
    if not {'decoder.yml','source.spm','target.spm','LICENSE','README.md'}<=set(names):raise ValueError('Archive lacks expected data')
    if z.getinfo('decoder.yml').file_size>100000:raise ValueError('Excessive decoder config')
    cfg=yaml.safe_load(z.read('decoder.yml'))
    models=cfg['models'];vocabs=cfg['vocabs']
    if len(models)!=1 or len(vocabs)!=2 or any(not re.fullmatch(r'[A-Za-z0-9_.+-]+',n) for n in models+vocabs):raise ValueError('Unrecognized decoder references')
    if not models[0].endswith('.npz') or any(not v.endswith(('.yml','.yaml','.json')) for v in vocabs):raise ValueError('Unrecognized file types')
    for n in dict.fromkeys(['decoder.yml','source.spm','target.spm','LICENSE','README.md']+models+vocabs):
     i=z.getinfo(n)
     if i.is_dir() or not 0<i.file_size<LIMIT or (i.external_attr>>16)&0o170000==0o120000:raise ValueError('Unsafe archive member')
     with z.open(i) as src,(raw/n).open('xb') as dst:shutil.copyfileobj(src,dst,1024*1024)
   # Reject pickled/object model arrays before conversion, and record all source identity.
   with np.load(raw/models[0],allow_pickle=False) as data:
    for key in data.files:
     a=data[key]
     if a.dtype.hasobject:raise ValueError('Object data forbidden')
   receipt['source_members']={f.name:{'bytes':f.stat().st_size,'sha256':sha(f)} for f in sorted(raw.iterdir())}
   license_text=(raw/'LICENSE').read_text('utf8')
   if not ('Attribution 4.0 International' in license_text or 'creativecommons.org/licenses/by/4.0' in license_text.lower()):
    raise ValueError('Unverified license')
   OpusMTConverter(str(raw)).convert(str(model),quantization='int8')
   for n in ('source.spm','target.spm','LICENSE','README.md'):shutil.copyfile(raw/n,model/n)
   receipt['converted_files']={f.name:{'bytes':f.stat().st_size,'sha256':sha(f)} for f in sorted(model.iterdir())}
   src=sp.SentencePieceProcessor(model_file=str(model/'source.spm'));tgt=sp.SentencePieceProcessor(model_file=str(model/'target.spm'))
   tr=ctranslate2.Translator(str(model),device='cpu',compute_type='int8',intra_threads=2,inter_threads=1)
   # Compare the actual specialist draft both as a complete paragraph and sentence-aligned.
   sentences=re.split(r'(?<=[.!?。！？])\s+|(?<=[。！？])(?=\S)',case.source)
   sentences=[s for s in sentences if s.strip()]
   def infer(s):
    res=tr.translate_batch([src.encode(s,out_type=str)],beam_size=6,max_decoding_length=512)
    return tgt.decode(res[0].hypotheses[0])
   receipt['whole']=infer(case.source)
   receipt['aligned']=[{'source':s,'draft':infer(s)} for s in sentences]
   receipt['status']='awaiting_independent_review'
 except Exception as e:
  receipt.update(status='execution_failed',error=type(e).__name__+': '+str(e)[:1000])
 out.mkdir(parents=True,exist_ok=True)
 (out/f'candidate-{case_id:02}.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(case_id,receipt['status'],flush=True)
 return receipt['status']=='awaiting_independent_review'
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--cases',nargs='+',type=int,choices=tuple(SPECS),required=True);p.add_argument('--out',type=Path,required=True)
 a=p.parse_args();ok=[diag(i,a.out) for i in a.cases]
 raise SystemExit(0 if all(ok) else 1)
