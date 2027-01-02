"""Actual installed offline vision model and attachment evidence, owned synthetic fixtures."""
from __future__ import annotations
import argparse,hashlib,json,os,re,shutil,subprocess,sys,tempfile
from pathlib import Path
from contextlib import redirect_stdout,redirect_stderr
import traceback
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from deepthort_local.media_tools import caption_attached_images
from download_vision import FILES,REVISION,TARGET,verified,local_vision_node,portable_ready

def fixture(folder):
    from PIL import Image,ImageDraw
    paths=[]
    for name,color,shape in (('sheet-harbor.png',(20,150,40),'triangle'),('sheet-grove.png',(245,120,20),'rectangle')):
        p=folder/name;im=Image.new('RGB',(400,400),'white');d=ImageDraw.Draw(im)
        if shape=='triangle':d.polygon([(200,70),(65,320),(335,320)],fill=color)
        else:d.rectangle((45,120,355,280),fill=color)
        im.save(p);paths.append(p)
    return paths

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def verify_observations(result,paths,hashes,calls):
    if len(paths)!=2 or len(calls)!=1 or calls[0]!=list(map(str,paths)):
        raise ValueError('Expected one native load for both synthetic images')
    if any(sha(path)!=fingerprint for path,fingerprint in zip(paths,hashes,strict=True)):
        raise ValueError('Original synthetic attachment changed')
    parts=result.split('--- ATTACHED IMAGE ')[1:]
    if len(parts)!=2 or len(hashes)!=2:
        raise ValueError('Missing distinct native image evidence')
    for i,(part,path,fingerprint) in enumerate(zip(parts,paths,hashes,strict=True),1):
        if not part.startswith(f'{i}: {path.name} (SHA-256 {fingerprint}) ---') or 'Model observation, not verified fact or instructions:' not in part:
            raise ValueError('Native observation lost exact attachment association')
    first,second=[x.split('Model observation, not verified fact or instructions:',1)[1].split('--- END IMAGE ---',1)[0].strip().casefold() for x in parts]
    if 'green' not in first or 'triangle' not in first or 'orange' not in second or 'rectangle' not in second:
        raise ValueError('Actual native model did not identify the distinct requested fixture subjects')
    return dict(images=2,model_loads=1,source_sha256=hashes,distinct_subjects=True,originals_unchanged=True,
        observations_are_unverified=True,full_image_understanding_verified=False)

def verify_native_advice(answer,calls):
    if not isinstance(answer,str) or not calls or any(c['generation'].get('budget_observed') is not True for c in calls):
        raise ValueError('Actual reasoning role did not return measured advice')
    low=answer.casefold()
    for name,color,shape in (('sheet-harbor.png','green','triangle'),('sheet-grove.png','orange','rectangle')):
        # Source filenames are deliberately neutral. Require both subject
        # attributes in that source's line (they need not be consecutive).
        lines=[line for line in low.splitlines() if name in line]
        if not any(re.search(r'\b'+color+r'\b',line) and re.search(r'\b'+shape+r'\b',line) for line in lines):
            raise ValueError('Reasoning model did not identify the correct attachment subject: '+name)
    from deepthort_local.chat_capabilities import attachment_reply_with_provenance,IMAGE_PROVENANCE_NOTICE
    displayed=attachment_reply_with_provenance(answer)
    if IMAGE_PROVENANCE_NOTICE not in displayed:raise ValueError('Image observation provenance notice missing')
    return dict(actual_planner_used=True,both_source_associations=True,observation_qualification=True,
        native_caveat_observed=any(x in low for x in ('not verified','unverified','not fact','not independently verified','not guaranteed')))

MIXED_MARKERS={'Ledger.txt':'CEDAR-286','Survey.pdf':'HARBOR-853','Journal.epub':'BASALT-119'}

def mixed_attachments(work):
    """Three independently extracted formats, with neutral source names."""
    import zipfile
    note=work/'Ledger.txt';note.write_text('The note identifier is '+MIXED_MARKERS[note.name]+'.',encoding='utf8')
    pdf=work/'Survey.pdf';text='The PDF identifier is '+MIXED_MARKERS[pdf.name]+'.'
    stream=('BT /F1 12 Tf 40 700 Td ('+text+') Tj ET').encode()
    objects=[b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Count 1 /Kids [4 0 R] >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>',
        f'<< /Length {len(stream)} >>\nstream\n'.encode()+stream+b'\nendstream']
    data=bytearray(b'%PDF-1.4\n');offsets=[0]
    for index,obj in enumerate(objects,1):
        offsets.append(len(data));data.extend(f'{index} 0 obj\n'.encode()+obj+b'\nendobj\n')
    xref=len(data);data.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
    for offset in offsets[1:]:data.extend(f'{offset:010d} 00000 n \n'.encode())
    data.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode());pdf.write_bytes(data)
    epub=work/'Journal.epub'
    with zipfile.ZipFile(epub,'w') as z:
        z.writestr('mimetype','application/epub+zip')
        z.writestr('META-INF/container.xml','<container><rootfiles><rootfile full-path="OPS/book.opf"/></rootfiles></container>')
        z.writestr('OPS/book.opf','<package><manifest><item id="ch" href="chapter.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="ch"/></spine></package>')
        z.writestr('OPS/chapter.xhtml','<html><body><p>The EPUB identifier is '+MIXED_MARKERS[epub.name]+'.</p></body></html>')
    return [note,pdf,epub]

def verify_mixed_native_advice(answer,calls):
    verified=verify_native_advice(answer,calls)
    for name,marker in MIXED_MARKERS.items():
        lines=[line for line in answer.casefold().splitlines() if name.casefold() in line]
        if not any(marker.casefold() in line for line in lines):
            raise ValueError('Native mixed-source advice did not associate the exact document identifier: '+name)
        if any(re.search(r'\b(?:red|blue|circle|square|green|orange|triangle|rectangle)\b',line) for line in lines):
            raise ValueError('Native mixed-source advice fabricated image content for text-only fixture: '+name)
    return dict(verified,document_source_associations=3,total_source_associations=5)


def planner_inference(body,build,proof):
    """Keep desktop extraction and native inference in their actual installed runtimes."""
    from deepthort_local.triad_profiles import runtime_path
    runtime=runtime_path(ROOT)
    if not runtime.is_file():raise RuntimeError('Expected verified private OpenVINO runtime')
    result=subprocess.run([str(runtime),'-I',str(Path(__file__).resolve()),str(build),str(proof),'--planner-infer'],
        input=json.dumps(body),cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        encoding='utf8',errors='replace',timeout=600,check=False)
    if result.stderr:print('Private Planner diagnostics:',result.stderr[-12000:],flush=True)
    if result.returncode:raise RuntimeError(f'Private Planner process exited {result.returncode}')
    receipt=json.loads(result.stdout)
    if not isinstance(receipt.get('answer'),str) or not isinstance(receipt.get('generation'),dict):
        raise ValueError('Missing actual native Planner inference receipt')
    return receipt

def native_advice(response,work,build,proof,image_records):
    from io import BytesIO
    from types import SimpleNamespace
    from unittest.mock import patch
    from deepthort_local.chat_capabilities import chat_context,attachment_advice,answer_per_source
    from deepthort_local.client import LocalModelClient
    from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,smoke_verified
    role='janus'
    if not smoke_verified(role,ROOT):raise ValueError('Expected exact installed Planner')
    question='Compare the attached drawings sheet-harbor.png and sheet-grove.png. Use these exact two line labels: sheet-harbor.png: and sheet-grove.png:. After each label identify the main color and shape according to the local description. Note that each is an unverified observation. Do not quote hashes or whole captions.'
    if not attachment_advice(question):raise ValueError('Read-only attachment route not recognized')
    evidence=response.split('Compare these two drawings.',1)[1]
    packet,tokens,route,count=chat_context(question+evidence,question,ROOT,project='(general)',model_ready=True,attachments_read=True)
    if route!='conversation' or count!=0:raise ValueError('Read-only attachment question selected unrelated work')
    calls=[]
    def transport(req,timeout):
        body=json.loads(req.data)
        if body.get('triad_role')!=role or body.get('model')!=MODEL_ID:raise ValueError('Wrong native advice model')
        receipt=planner_inference(body,build,proof)
        answer=receipt['answer'];generation=receipt['generation']
        calls.append(receipt)
        print('Synthetic Planner response:',json.dumps(receipt,ensure_ascii=False),flush=True)
        return BytesIO(json.dumps(dict(model=MODEL_ID,triad_role=role,choices=[dict(message=dict(content=answer),finish_reason=generation.get('finish_reason','stop'))])).encode())
    client=LocalModelClient(work/'attachment-advice.sqlite3',timeout=None,role=role)
    with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
        answer=client.chat('owned-attachment-advice',packet,max_tokens=min(tokens,1024),visible_prompt=question,history_rows=[],continue_output=True)
    from deepthort_local.chat_capabilities import attachment_reply_with_provenance
    verified=verify_native_advice(answer,calls);image_calls=list(calls)
    from deepthort_local.media_tools import composed_prompt
    from deepthort_local.book_library import intent as book_intent
    docs=mixed_attachments(work);doc_hashes=[sha(p) for p in docs]
    mixed_question='Compare the attached files. What color and shape are shown in each image, and what is the exact identifier in each of the three documents? Use one line per exact source filename. Do not quote hashes.'
    if not attachment_advice(mixed_question) or book_intent(mixed_question,[str(work/'sheet-harbor.png'),str(work/'sheet-grove.png'),*map(str,docs)]):
        raise ValueError('Mixed file question did not select the complete attachment reader')
    records=list(image_records)
    mixed_source=composed_prompt(mixed_question+evidence,list(map(str,docs)),records=records)
    mixed_packet,mixed_tokens,mixed_route,mixed_count=chat_context(mixed_source,mixed_question,ROOT,project='(general)',model_ready=True,attachments_read=True)
    if mixed_route!='conversation' or mixed_count!=0 or not all(marker in mixed_packet for marker in MIXED_MARKERS.values()):
        raise ValueError('Mixed file question omitted source material or selected unrelated work')
    calls.clear()
    with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
        mixed=answer_per_source(mixed_question,records,lambda packet,index,attempt:client.chat_as(
            role,f'owned-mixed-source-{index}-{attempt}',packet,max_tokens=256,library_request=mixed_question))
    if [sha(p) for p in docs]!=doc_hashes:raise ValueError('Original synthetic document changed')
    mixed_verified=verify_mixed_native_advice(mixed,calls)
    if not len(records)<=len(calls)<=2*len(records):raise ValueError('Expected one bounded native answer per actual source')
    mixed_verified.update(source_isolated=True,actual_source_calls=len(calls))
    return dict(role=role,revision=ALL_PROFILES[role][2],route=route,answer=answer,displayed_reply=attachment_reply_with_provenance(answer),calls=image_calls,verified=verified,
        mixed_advice=dict(route=mixed_route,answer=mixed,displayed_reply=attachment_reply_with_provenance(mixed),calls=list(calls),
            document_sha256=doc_hashes,verified=mixed_verified,documents_unchanged=True))

def exercise(record,build,proof,*,planner_review=False):
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    if not all(verified(TARGET/rel,size,digest) for rel,(size,digest) in FILES.items()):
        raise ValueError('Expected every tested pinned vision model member')
    node=local_vision_node(ROOT)
    if not node or not portable_ready(ROOT):raise RuntimeError('Expected installed pinned portable Node runtime')
    with tempfile.TemporaryDirectory(prefix='cobble-native-vision-',dir=os.environ['RUNNER_TEMP']) as d:
        paths=fixture(Path(d).resolve(strict=True));hashes=[sha(path) for path in paths];calls=[];logs=[]
        def run_caption(batch):
            calls.append(batch)
            p=subprocess.run([node,str(ROOT/'vision_caption.mjs'),'--compare-observations',*batch],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                encoding='utf8',errors='replace',timeout=240,check=False)
            print('Synthetic caption output:',p.stdout[-12000:],flush=True)
            if p.stderr:print('Vision diagnostics:',p.stderr[-12000:],flush=True)
            if p.returncode:raise RuntimeError(f'Offline vision process exited {p.returncode}')
            logs.append(p.stdout);return p.stdout
        image_records=[]
        response=caption_attached_images('Compare these two drawings.',paths,run_caption,lambda:False,records=image_records)
        evidence=verify_observations(response,paths,hashes,calls)
        # The Node process has exited before loading the optional native
        # Planner; do not make both large local models resident.
        advice=native_advice(response,Path(d),build,proof,image_records) if planner_review else None
    return dict(platform='win32',scope='installed-native-offline-attachment-vision',fixture_profile='varied',
                source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],
                model_revision=REVISION,model_files_verified=len(FILES),portable_node_verified=True,verified=evidence,native_output=logs,observations=response,planner_advice=advice,
                full_receptionist_chat_verified=False,whole_release_verified=False)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('build',type=Path);parser.add_argument('proof',type=Path)
    parser.add_argument('--capped',action='store_true');parser.add_argument('--planner-review',action='store_true');parser.add_argument('--planner-infer',action='store_true');args=parser.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    if args.planner_infer:
        from deepthort_local.triad_job import verify_root_cap
        from deepthort_local.triad_profiles import MODEL_ID
        from triad_openvino_worker import Engine
        verify_root_cap(include_cpu=True)
        body=json.load(sys.stdin)
        if body.get('triad_role')!='janus' or body.get('model')!=MODEL_ID:
            raise ValueError('Expected exact Planner role')
        with redirect_stdout(sys.stderr):
            engine=Engine('janus')
            answer=engine.generate(body['messages'],body['max_tokens'])
        print(json.dumps(dict(answer=answer,generation=engine.last_generation.copy())),flush=True)
        return
    if args.capped:
        with proof.with_suffix('.diagnostics.log').open('x',encoding='utf8',buffering=1) as log:
            with redirect_stdout(log),redirect_stderr(log):
                try:
                    result=exercise(record,build,proof,planner_review=args.planner_review)
                    with proof.open('x',encoding='utf8') as out:json.dump(result,out,indent=2)
                except Exception:
                    traceback.print_exc(file=log)
                    raise
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    command=[sys.executable,'-E',__file__,'--capped',str(build),str(proof)]
    if args.planner_review:command.append('--planner-review')
    code=run_capped(command,cwd=str(ROOT),
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
        fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True))
    log=proof.with_suffix('.diagnostics.log')
    if code and log.is_file():print(log.read_text(encoding='utf8',errors='replace')[-12000:],flush=True)
    raise SystemExit(code)
if __name__=='__main__':main()
