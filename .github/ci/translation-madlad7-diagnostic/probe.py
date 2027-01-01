"""Data-only candidate evaluation, not a Cobble acceptance test."""
import hashlib, json, os, pathlib, re, shutil, sys, time, urllib.request
from urllib.parse import urlsplit
HERE=pathlib.Path(__file__).resolve().parent
M=json.loads((HERE/'manifest.json').read_text())
REPO=M['repo']; REV=M['revision']
BASE='https://huggingface.co/'+REPO+'/resolve/'+REV+'/'
FILES=M['files']
P=pathlib.Path(sys.argv[2])
def allowed(url):
    u=urlsplit(url)
    if u.scheme!='https' or u.username or u.password or u.port not in (None,443):return False
    if u.hostname=='huggingface.co':
        return any(u.path in ('/'+REPO+'/resolve/'+REV+'/'+name,'/api/resolve-cache/models/'+REPO+'/'+REV+'/'+name) for name in FILES)
    if u.hostname in ('us.aws.cdn.hf.co','cas-bridge.xethub.hf.co'):
        return bool(re.fullmatch(r'/xet-bridge-us/669506b72d25bd04e942b1c4/[0-9a-f]{64}',u.path))
    return False
class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed(newurl):raise ValueError('Unapproved publisher data redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def verify(path,expected):
    h=hashlib.sha256(); size=0
    with path.open('rb') as f:
        for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b);size+=len(b)
    return size==expected['size'] and h.hexdigest()==expected['sha256']
def acquire():
    P.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(P).free<sum(v['size'] for v in FILES.values())+512*1024**2:raise RuntimeError('Insufficient free disk')
    opener=urllib.request.build_opener(Redirect())
    for name,v in FILES.items():
        dest=P/name
        if dest.is_file() and verify(dest,v):continue
        partial=dest.with_suffix(dest.suffix+'.partial')
        h=hashlib.sha256();total=0
        with opener.open(urllib.request.Request(BASE+name+'?download=true',headers={'User-Agent':'Cobble isolated model diagnostic'}),timeout=120) as response,partial.open('wb') as f:
            if not allowed(response.geturl()):raise RuntimeError('Unexpected final data host')
            for b in iter(lambda:response.read(8*1024*1024),b''):
                total+=len(b)
                if total>v['size']:raise RuntimeError('File size exceeds pin')
                h.update(b);f.write(b)
        if total!=v['size'] or h.hexdigest()!=v['sha256']:raise RuntimeError('Model data mismatch')
        partial.replace(dest);print(name,total,h.hexdigest(),flush=True)
def diagnostic():
    for name,v in FILES.items():
        if not verify(P/name,v):raise RuntimeError('Model data mismatch')
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',DO_NOT_TRACK='1',OMP_NUM_THREADS='2')
    import ctranslate2 as ct2, sentencepiece as sp
    output=pathlib.Path(sys.argv[3]); output.parent.mkdir(parents=True,exist_ok=True)
    marker={'model_revision':REV,'model_sha256':FILES['model.bin']['sha256'],'runtime':ct2.__version__,'diagnostic_only':True,'semantic_cases_verified':0,'loaded':False}
    output.write_text(json.dumps(marker)+'\n',encoding='utf-8')
    print('Loading pinned 7B candidate',flush=True)
    tokenizer=sp.SentencePieceProcessor(model_file=str(P/'spiece.model'))
    tr=ct2.Translator(str(P),device='cpu',intra_threads=2,inter_threads=1,compute_type='int8')
    marker['loaded']=True
    with output.open('a',encoding='utf-8') as f:
        f.write(json.dumps(marker)+'\n');f.flush()
        cases=json.loads((HERE/'cases.json').read_text())
        for case in sorted(cases,key=lambda x:({'Malagasy':0,'Swahili':1,'Cebuano':2}[x['lang']],x['id'])):
            t=time.monotonic()
            r=tr.translate_batch([tokenizer.encode('<2en> '+case['source'],out_type=str)+['</s>']],beam_size=4,max_decoding_length=128)[0]
            text=tokenizer.decode([x for x in r.hypotheses[0] if x not in ('</s>','<s>','<pad>')])
            row={'id':case['id'],'lang':case['lang'],'source':case['source'],'output':text,'seconds':round(time.monotonic()-t,2)}
            f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush()
            print('completed',case['id'],row['seconds'],flush=True)
if sys.argv[1]=='acquire':acquire()
elif sys.argv[1]=='diagnostic':diagnostic()
else:raise ValueError('Unexpected command')
