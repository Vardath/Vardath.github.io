"""Fetch and convert a fixed, explicitly selected local translation pack.

A caller must present this exact option for approval before invoking the
installer. This script never takes a URL, package name, or owner text as input.
"""
from __future__ import annotations
import argparse,hashlib,json,os,subprocess,sys,tempfile
from pathlib import Path
import sqlite3
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from deepthort_local.translation_specialist import PACKS,FINAL,root_default,sha
from deepthort_local import translation_multilingual as broad
from deepthort_local import translation_indic as indic
from deepthort_local import translation_modern_morphology as grammar
from deepthort_local import translation_neural as neural
from deepthort_local import translation_lid as lid
from deepthort_local import translation_reference_db as reference
from deepthort_local import translation_reference_full as full_reference
from deepthort_local import translation_reference_editions as reference_editions
from deepthort_local import translation_reference_tatoeba as reference_tatoeba
from deepthort_local import translation_reference_geonames as reference_geonames
from deepthort_local import translation_reference_lexemes as reference_lexemes
from deepthort_local import translation_reference_grambank as reference_grambank
from deepthort_local import translation_reference_cldf as reference_cldf
from deepthort_local import translation_reference_eldamo as reference_eldamo
from deepthort_local import translation_reference_klingon as reference_klingon
from deepthort_local import translation_reference_linku as reference_linku
from deepthort_local import translation_reference_lojban as reference_lojban
from deepthort_local import translation_reference_lensisku as reference_lensisku
from deepthort_local import translation_reference_ido as reference_ido
from deepthort_local import translation_reference_revo as reference_revo
from deepthort_local import translation_reference_slq as reference_slq
from deepthort_local import translation_reference_volapuk_history as reference_volapuk
from deepthort_local import translation_reference_komusan as reference_komusan
from deepthort_local import translation_reference_navi as reference_navi
from deepthort_local import translation_reference_freedict as reference_freedict
from deepthort_local import translation_reference_cldr as reference_cldr
from deepthort_local import translation_reference_apertium as reference_apertium
from deepthort_local import translation_reference_giella as reference_giella
from deepthort_local import translation_reference_classical as reference_classical
from deepthort_local import translation_reference_redirects as reference_redirects
from deepthort_local import translation_reference_grammar as reference_grammar
from deepthort_local import translation_reference_syntax as reference_syntax
from deepthort_local import translation_reference_parallel as reference_parallel
from deepthort_local import translation_reference_thesaurus as reference_thesaurus
from deepthort_local import translation_reference_conceptnet as reference_conceptnet
from deepthort_local import translation_reference_wikipron as reference_wikipron
from deepthort_local import translation_reference_dictionaria as reference_dictionaria
from deepthort_local import translation_reference_apics as reference_apics
from deepthort_local import translation_reference_okwu as reference_okwu
from deepthort_local import translation_reference_panlex as reference_panlex
from deepthort_local import translation_reference_etymdb as reference_etymdb
from deepthort_local import translation_reference_glottolog as reference_glottolog
from deepthort_local import translation_reference_scripts as reference_scripts
from deepthort_local import translation_reference_phonology as reference_phonology
INSTALL_PACKS=(*PACKS,broad.PACK,indic.PACK,grammar.PACK,*neural.PACKS,reference.PACK,*((full_reference.PACK,) if full_reference.spec() else ()))

class ReviewedPublisherOnly(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        raise ValueError('Publisher redirected away from the reviewed exact archive')


def acquire(pair,root):
    # The pack is public, fixed version, and has an independently reviewed digest.
    url=PACKS[pair]['url']
    target=Path(root)/'model.zip'
    h=hashlib.sha256();total=0
    with build_opener(ReviewedPublisherOnly()).open(Request(url,headers={'User-Agent':'Cobble local translation pack installation'}),timeout=60) as r,target.open('xb') as w:
        final=urlsplit(r.geturl())
        if r.geturl()!=url or final.scheme!='https' or final.hostname!='object.pouta.csc.fi':raise ValueError('Unexpected publisher download destination')
        for block in iter(lambda:r.read(1024*1024),b''):
            total+=len(block)
            if total>320_000_000:raise ValueError('Publisher archive exceeds reviewed size bound')
            h.update(block);w.write(block)
    if h.hexdigest()!=PACKS[pair]['archive_sha256']:raise ValueError('Publisher archive differs from reviewed digest')
    return target

def report_stage(stage):
    # No owner input or external credentials are part of this fixed pack
    # installation. Emit only a bounded stage label, not download details.
    print('COBBLE_PACK_STAGE '+stage,flush=True)


def ensure_language_identifier(runtime):
    """Install the fixed language identifier once, without replacing models."""
    from deepthort_local.disk_gate import require_storage
    from deepthort_local.source_security import linked
    base=root_default();base.mkdir(parents=True,exist_ok=True)
    if linked(base) or linked(base.parent):raise ValueError('Unsafe language identifier root')
    reserve=require_storage(base,install=True,app_root=ROOT,temp=base)['reserve_bytes']
    desktop=ROOT/'runtime'/'desktop-python'/'python.exe'
    interpreters=[runtime]+([desktop] if desktop.is_file() and desktop!=runtime else [])
    missing=[]
    for python in interpreters:
        check=subprocess.run([str(python),'-c','from deepthort_local.translation_lid import runtime_ready; assert runtime_ready()'],cwd=ROOT,capture_output=True,text=True)
        if check.returncode:missing.append(python)
    if missing:
        report_stage('pinned_dependencies')
        lock=str(ROOT/'requirements-translation-lid-win312.txt')
        numpy_lock=str(ROOT/'requirements-translation-lid-numpy-win312.txt')
        with tempfile.TemporaryDirectory(prefix='cobble-language-identifier-wheel-') as wheels:
            download=lambda lock:subprocess.run([str(runtime),'-m','pip','--isolated','download','--only-binary=:all:','--require-hashes','--no-deps','--no-input','--index-url','https://pypi.org/simple','--dest',wheels,'-r',lock],cwd=ROOT,check=True)
            install=lambda python,lock:subprocess.run([str(python),'-m','pip','--isolated','install','--only-binary=:all:','--require-hashes','--no-deps','--no-input','--no-index','--find-links',wheels,'-r',lock],cwd=ROOT,check=True)
            download(lock)
            numpy_downloaded=False
            for python in missing:
                # Keep any compatible existing NumPy, rather than replacing
                # shared libraries. Missing desktop NumPy uses the reviewed pin.
                check=subprocess.run([str(python),'-c',"from importlib.metadata import distributions; print(next((d.version for d in distributions() if (d.metadata.get('Name') or '').lower() == 'numpy'), 'missing'))"],cwd=ROOT,capture_output=True,text=True,check=True)
                observed=check.stdout.strip()
                if observed=='missing':
                    if not numpy_downloaded:download(numpy_lock);numpy_downloaded=True
                    install(python,numpy_lock)
                elif not observed.split('.')[0].isdigit() or int(observed.split('.')[0])<2:
                    raise ValueError('Existing NumPy is incompatible with the pinned identifier; retained unchanged')
                install(python,lock)
    report_stage('publisher_model_data')
    lid.acquire(base,reserve_bytes=reserve)
    # Actual native inference smoke through the same interpreters that use
    # the identifier; this is not translation-quality acceptance.
    for python in interpreters:
        subprocess.run([str(python),'-c','from deepthort_local.translation_lid import verify_runtime,root_default; verify_runtime(root_default())'],cwd=ROOT,check=True)

def _uses_language_identifier(pair):
    return pair in (*PACKS,broad.PACK,indic.PACK,*neural.PACKS)


def install(pair):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import runtime_path
    from deepthort_local.intelligence_mode_readiness import installation_guard
    report_stage('resource_admission')
    verify_root_cap(include_cpu=True)
    if sys.platform!='win32' or pair not in INSTALL_PACKS:raise ValueError('Unsupported Windows specialist install')
    runtime=runtime_path(ROOT)
    if not runtime.is_file():raise ValueError('Install Cobble private runtime first')
    def receipt(downloaded):
        if pair==full_reference.PACK:return full_reference.install_receipt(downloaded)
        if pair==reference.PACK:return reference.install_receipt(downloaded)
        if pair==broad.PACK:return broad.install_receipt(downloaded)
        if pair==indic.PACK:return indic.install_receipt(downloaded)
        if pair in neural.PACKS:return neural.install_receipt(pair,downloaded)
        if pair==grammar.PACK:return grammar.install_receipt(downloaded)
        return dict(pair=pair,archive_sha256=PACKS[pair]['archive_sha256'],model_sha256=PACKS[pair]['files']['model.bin']['sha256'],license=PACKS[pair]['license'],downloaded=downloaded)
    # Run actual conversion in the same private interpreter; no Windows job or
    # resource-limit change, no automatic model or library replacement.
    report_stage('installation_lock')
    with installation_guard(ROOT):
        report_stage('existing_pack_verification')
        if _uses_language_identifier(pair):
            # Verify the identifier separately before returning a cached pack.
            ready=subprocess.run([str(runtime),'-I',str(__file__),'--verify-language-identifier'],cwd=ROOT,capture_output=True,text=True)
            if ready.returncode:ensure_language_identifier(runtime)
        verified=subprocess.run([str(runtime),'-I',str(__file__),'--verify',pair],cwd=ROOT,capture_output=True,text=True)
        if verified.returncode==0:
            return receipt(False)
        report_stage('runtime_compatibility')
        subprocess.run([str(runtime),'-I','-c','import struct,sys; assert sys.version_info[:2]==(3,12) and struct.calcsize("P")==8'],cwd=ROOT,check=True)
        if pair==full_reference.PACK:
            report_stage('storage_and_safety')
            from deepthort_local.disk_gate import require_storage
            import shutil
            base=reference._safe_root(reference.ROOT)
            reserve=require_storage(base,install=True,app_root=ROOT,temp=base)['reserve_bytes']
            # Source + large multilingual index. Resume preserves prior data
            # and checks free space during construction.
            full_source=base/"full-reference.source.gz"
            partial_source=base/"full-reference.source.gz.part"
            from deepthort_local.source_security import linked
            already=full_source.stat().st_size if full_source.is_file() and not linked(full_source) else partial_source.stat().st_size if partial_source.is_file() and not linked(partial_source) else 0
            remaining=max(0,full_reference.spec()["bytes"]-already)
            conceptnet_remaining=0 if reference_conceptnet.ready(base) else 5*1024**3
            if shutil.disk_usage(base).free<reserve+conceptnet_remaining+remaining:raise ValueError('Insufficient storage for full translation reference source')
            report_stage('publisher_model_data')
            subprocess.run([str(runtime),'-I',str(__file__),'--reference-full-data',str(reserve)],cwd=ROOT,check=True)
            report_stage('completed')
            return receipt(True)
        if pair==reference.PACK:
            report_stage('pinned_thai_reference_dependency')
            # The receptionist/translation orchestration also executes inside
            # desktop Python. Both installed interpreters must see the same pin.
            desktop=ROOT/'runtime'/'desktop-python'/'python.exe'
            interpreters=[runtime]+([desktop] if desktop.is_file() else [])
            with tempfile.TemporaryDirectory(prefix='cobble-thai-wheel-') as wheels:
                lock=str(ROOT/'requirements-translation-thai-win312.txt')
                subprocess.run([str(runtime),'-m','pip','--isolated','download','--only-binary=:all:','--require-hashes','--no-deps','--no-input','--index-url','https://pypi.org/simple','--dest',wheels,'-r',lock],cwd=ROOT,check=True)
                for python in interpreters:
                    subprocess.run([str(python),'-m','pip','--isolated','install','--only-binary=:all:','--require-hashes','--no-deps','--no-input','--no-index','--find-links',wheels,'-r',lock],cwd=ROOT,check=True)
                    subprocess.run([str(python),'-c','from deepthort_local.translation_reference_thai_runtime import verify; verify(); from deepthort_local.translation_reference_dbnary import verify_runtime; verify_runtime()'],cwd=ROOT,check=True)
            report_stage('storage_and_safety')
            from deepthort_local.disk_gate import require_storage
            import shutil
            base=reference._safe_root(reference.ROOT)
            reserve=require_storage(base,install=True,app_root=ROOT,temp=base)['reserve_bytes']
            def needs_index(k,v):
                try:return reference._index_schema(base/(k+".sqlite"),v)!=reference.SCHEMA
                except (OSError,ValueError,KeyError,sqlite3.Error):return True
            remaining=sum(max(v["bytes"],v.get("uncompressed_bytes",0))*(8 if v["kind"]=="unimorph" else 5) for k,v in reference.packs().items() if needs_index(k,v))
            syntax_remaining=sum(v['bytes']*3 for k,v in reference_syntax.SOURCES.items() if not (base/('ud-'+k+'.sqlite')).is_file())
            comparative_remaining=sum(sum(x['bytes'] for x in v['files'].values())*9 for k,v in reference_cldf.sources().items() if not (reference_cldf._dir(k,base)/'reference.sqlite').is_file())
            from deepthort_local.translation_reference_dbnary import remaining_storage as dbnary_remaining_storage
            classical_remaining=0
            for k,v in reference_classical.sources().items():
                folder=reference_classical._dir(k,base,v)
                if (folder/'reference.sqlite').is_file():continue
                if v['format']=='dbnary-ontolex':
                    classical_remaining+=dbnary_remaining_storage(v,folder)
                else:
                    classical_remaining+=max(sum(x['bytes'] for x in v['files'].values())*5,sum(x['bytes'] for x in v['files'].values())+v.get('index_bytes_estimate',0))
            freedict_remaining=0
            freedict_migration_peak=0
            for k,v in reference_freedict.sources().items():
                db=reference_freedict._open(k,base)
                if db is not None:
                    db.close()
                    continue
                source,index=reference_freedict._paths(base,k)
                if index.is_file() and not reference_freedict.linked(index):
                    # A reverse-index migration retains the old DB until the
                    # replacement verifies; account for temporary peak and growth.
                    old_size=index.stat().st_size
                    replacement=max(v["bytes"]*12,old_size*2)
                    freedict_remaining+=replacement-old_size
                    freedict_migration_peak=max(freedict_migration_peak,old_size)
                else:
                    freedict_remaining+=v["bytes"]*12
            freedict_remaining+=freedict_migration_peak
            cldr_remaining=0 if reference_cldr.ready(base) else sum(v["bytes"]*15 for v in reference_cldr.MANIFEST.values())
            apertium_remaining=sum(v["bytes"]*14 for k,v in reference_apertium.sources().items() if not reference_apertium._paths(base,k)[1].is_file())
            giella_remaining=sum(v["bytes"]*14 for k,v in reference_giella.sources().items() if not reference_giella._paths(base,k)[1].is_file())
            if shutil.disk_usage(base).free<reserve+remaining+reference_panlex.remaining_bytes(base)+syntax_remaining+comparative_remaining+classical_remaining+freedict_remaining+cldr_remaining+apertium_remaining+giella_remaining+(0 if reference_dictionaria.ready(base) else 250*1024**2)+(0 if reference_apics.ready(base) else 100*1024**2)+(0 if reference_okwu.ready(base) else 220*1024**2)+(0 if reference_wikipron.ready(base) else 1500*1024**2)+(0 if reference_etymdb.ready(base) else 750*1024**2)+(0 if reference_glottolog.ready(base) else 400*1024**2)+(0 if reference_eldamo.ready(base) else reference_eldamo.SOURCE["bytes"]*3)+(0 if reference_klingon.ready(base) else 80*1024**2)+(0 if reference_linku.ready(base) else 40*1024**2)+(0 if reference_lojban.ready(base) else reference_lojban.INDEX_BYTES)+(0 if reference_komusan.ready(base) else reference_komusan.INDEX_BYTES)+(0 if reference_navi.ready(base) else reference_navi.INDEX_BYTES)+2500*1024**2:raise ValueError('Insufficient space for reference data and index')
            report_stage('publisher_model_data')
            subprocess.run([str(runtime),'-I',str(__file__),'--reference-data',str(reserve)],cwd=ROOT,check=True)
            report_stage('completed')
            return receipt(True)
        report_stage('pinned_dependencies')
        subprocess.run([str(runtime),'-m','pip','--isolated','install','--only-binary=:all:','--require-hashes','--no-deps','--no-input',
            '--index-url','https://pypi.org/simple','-r',str(ROOT/'requirements-translation-specialist-win312.txt')],cwd=ROOT,check=True)
        if pair==grammar.PACK:
            subprocess.run([str(runtime),'-m','pip','--isolated','install','--only-binary=:all:','--require-hashes','--no-deps','--no-input','--index-url','https://pypi.org/simple','-r',str(ROOT/'requirements-translation-morphology-win312.txt')],cwd=ROOT,check=True)
        verified=subprocess.run([str(runtime),'-I',str(__file__),'--verify',pair],cwd=ROOT,capture_output=True,text=True)
        if verified.returncode==0:return receipt(False)
        report_stage('storage_and_safety')
        from deepthort_local.disk_gate import require_storage
        from deepthort_local.source_security import linked
        import shutil
        base=root_default();base.mkdir(parents=True,exist_ok=True)
        if linked(base) or linked(base.parent) or base.resolve().parent!=base.parent.resolve():
            raise ValueError('Unreviewed translation pack directory')
        reserve=require_storage(base,install=True,app_root=ROOT,temp=base)['reserve_bytes']
        if pair in neural.PACKS:
            total=sum(f['size'] for f in neural.MANIFEST[pair]['files'].values())
            if shutil.disk_usage(base).free<reserve+total+3*1024**3:raise ValueError('Insufficient neural translation storage')
            deps=base/neural.RUNTIME
            lock=ROOT/'requirements-translation-neural-win312.txt'
            if sha(lock)!='78270361508fc8fd0b501e049b07f4ec703b8f70041d057892f9b3b03ec5fce8':raise ValueError('Neural dependency lock differs')
            if not deps.exists():
                with tempfile.TemporaryDirectory(prefix='.neural-dependencies-',dir=base) as tmp:
                    staged=Path(tmp)/neural.RUNTIME
                    report_stage('pinned_dependencies')
                    subprocess.run([str(runtime),'-m','pip','--isolated','install','--only-binary=:all:','--require-hashes','--no-deps','--no-input','--no-compile','--index-url','https://pypi.org/simple','--target',str(staged),'-r',str(lock)],cwd=ROOT,check=True)
                    staged.rename(deps)
            if linked(deps):raise ValueError('Unsafe neural runtime path')
            report_stage('publisher_model_data')
            subprocess.run([str(runtime),'-I',str(__file__),'--neural-data',pair],cwd=ROOT,check=True)
            report_stage('completed')
            return receipt(True)
        if pair==grammar.PACK:
            if shutil.disk_usage(base).free<reserve+grammar.TOTAL_BYTES+grammar.TOTAL_ARCHIVES+128*1024**2:raise ValueError('Insufficient storage for morphology models')
            report_stage('publisher_model_data')
            subprocess.run([str(runtime),'-I',str(__file__),'--morphology-data'],cwd=ROOT,check=True)
            report_stage('completed')
            return receipt(True)
        if pair==indic.PACK:
            total=sum(m['size'] for pack in indic.MANIFEST.values() for m in pack['files'].values())
            if shutil.disk_usage(base).free<reserve+total+1024**3:raise ValueError('Insufficient storage for Indic specialist')
            deps=base/'indic-runtime'
            if not deps.exists():
                with tempfile.TemporaryDirectory(prefix='.indic-dependencies-',dir=base) as tmp:
                    staged=Path(tmp)/'indic-runtime'
                    subprocess.run([str(runtime),'-m','pip','--isolated','install','--only-binary=:all:','--require-hashes','--no-deps','--no-input','--no-compile','--index-url','https://pypi.org/simple','--target',str(staged),'-r',str(ROOT/'requirements-translation-indic-win312.txt')],cwd=ROOT,check=True)
                    staged.rename(deps)
            if linked(deps):raise ValueError('Unsafe Indic dependency path')
            report_stage('publisher_model_data')
            subprocess.run([str(runtime),'-I',str(__file__),'--indic-data'],cwd=ROOT,check=True)
            report_stage('completed')
            return receipt(True)
        if pair==broad.PACK:
            if shutil.disk_usage(base).free<reserve+broad.TOTAL_BYTES+1024**3:raise ValueError('Insufficient space for pinned multilingual pack')
            report_stage('publisher_model_data')
            subprocess.run([str(runtime),'-I',str(__file__),'--multilingual-data'],cwd=ROOT,check=True)
            report_stage('completed')
            return receipt(True)
        if shutil.disk_usage(base).free<reserve+1024**3:raise ValueError('Insufficient translation archive conversion working space')
        with tempfile.TemporaryDirectory(prefix='cobble-reviewed-specialist-',dir=base) as folder:
            report_stage('publisher_archive')
            path=acquire(pair,folder)
            report_stage('native_conversion')
            p=subprocess.run([str(runtime),'-I',str(__file__),'--convert',pair,str(path)],cwd=ROOT,check=True)
    report_stage('completed')
    return receipt(True)

def main():
    if len(sys.argv)==2 and sys.argv[1]=='--verify-language-identifier':
        from deepthort_local.triad_job import verify_root_cap
        verify_root_cap(include_cpu=True)
        lid.verify_runtime(root_default())
        desktop=ROOT/'runtime'/'desktop-python'/'python.exe'
        if desktop.is_file():
            subprocess.run([str(desktop),'-c','from deepthort_local.translation_lid import runtime_ready; assert runtime_ready()'],cwd=ROOT,check=True)
        return
    if len(sys.argv)==3 and sys.argv[1]=='--verify':
        from deepthort_local.triad_job import verify_root_cap
        from deepthort_local.translation_specialist import verify
        verify_root_cap(include_cpu=True)
        if _uses_language_identifier(sys.argv[2]):
            lid.verify(root_default())
            if not lid.runtime_ready():raise ValueError('Pinned language identifier missing')
        if sys.argv[2]==full_reference.PACK:
            full_reference.verify();reference_redirects.verify();reference_editions.verify_all();reference_tatoeba.verify();reference_geonames.verify();reference_lexemes.verify()
        elif sys.argv[2]==reference.PACK:
            from deepthort_local.translation_reference_thai_runtime import verify as verify_thai
            verify_thai()
            from deepthort_local.translation_reference_dbnary import verify_runtime
            verify_runtime()
            desktop=ROOT/'runtime'/'desktop-python'/'python.exe'
            if desktop.is_file() and Path(sys.executable).resolve()!=desktop.resolve():
                subprocess.run([str(desktop),'-c','from deepthort_local.translation_reference_thai_runtime import verify; verify(); from deepthort_local.translation_reference_dbnary import verify_runtime; verify_runtime()'],cwd=ROOT,check=True)
            reference.verify_all();reference_freedict.verify_all();reference_cldr.verify();reference_apertium.verify_all();reference_giella.verify_all();reference_grammar.verify();reference_grambank.verify();reference_cldf.verify_all();reference_classical.verify_all();reference_syntax.verify_all();reference_parallel.verify_all();reference_thesaurus.verify();reference_conceptnet.verify();reference_wikipron.verify();reference_dictionaria.verify_all();reference_apics.verify();reference_okwu.verify();reference_etymdb.verify();reference_glottolog.verify();reference_scripts.verify();reference_phonology.verify();reference_eldamo.verify();reference_klingon.verify();reference_linku.verify();reference_lojban.verify();reference_slq.verify();reference_komusan.verify();reference_navi.verify();reference_panlex.verify_all()
        elif sys.argv[2] in neural.PACKS:
            neural.private_environment();neural.verify(root_default(),sys.argv[2]);neural._runtime(root_default())
        elif sys.argv[2]==broad.PACK:broad.verify(root_default())
        elif sys.argv[2]==grammar.PACK:grammar.verified_pack(root_default())
        elif sys.argv[2]==indic.PACK:
            if not indic.ready(root_default()):raise ValueError('Indic dependencies unavailable')
            for direction in indic.MANIFEST:indic.verified(root_default(),direction)
        else:verify(root_default(),sys.argv[2])
        return
    if len(sys.argv)==3 and sys.argv[1]=='--reference-full-data':
        from deepthort_local.triad_job import verify_root_cap
        verify_root_cap(include_cpu=True)
        reserve=int(sys.argv[2])
        if reserve<0:raise ValueError('Invalid reserve')
        source=full_reference.acquire()
        full_reference.build(source,reserve_bytes=reserve,progress=lambda n:print('REFERENCE_RECORDS_SCANNED '+str(n),flush=True))
        full_reference.verify()
        reference_redirects.build(reserve_bytes=reserve,progress=lambda n:print("REFERENCE_REDIRECTS_SCANNED "+str(n),flush=True))
        reference_editions.install_all(reserve_bytes=reserve,progress=lambda code,n:print("REFERENCE_EDITION_RECORDS_SCANNED "+code+" "+str(n),flush=True))
        reference_tatoeba.install_all(reserve_bytes=reserve,progress=lambda name,n:print("REFERENCE_TATOEBA_RECORDS_SCANNED "+name+" "+str(n),flush=True))
        reference_geonames.install(reserve_bytes=reserve,progress=lambda name,n:print("REFERENCE_GEONAMES_RECORDS_SCANNED "+name+" "+str(n),flush=True))
        reference_lexemes.install(reserve_bytes=reserve,progress=lambda name,n:print("REFERENCE_WIKIDATA_RECORDS_SCANNED "+name+" "+str(n),flush=True));return
    if len(sys.argv) in (2,3) and sys.argv[1]=='--reference-data':
        from deepthort_local.triad_job import verify_root_cap
        verify_root_cap(include_cpu=True)
        reserve=int(sys.argv[2]) if len(sys.argv)==3 else 1024**3
        if reserve<0:raise ValueError("Invalid reserve")
        from deepthort_local.translation_reference_thai_runtime import verify as verify_thai
        verify_thai()
        reference.acquire_all();reference_freedict.install_all(reserve_bytes=reserve,progress=lambda name,n:print("REFERENCE_FREEDICT_ENTRIES_SCANNED "+name+" "+str(n),flush=True));reference_cldr.install(reserve_bytes=reserve,progress=lambda n:print("REFERENCE_CLDR_FILES_SCANNED "+str(n),flush=True));reference_apertium.install_all(reserve_bytes=reserve,progress=lambda name,n:print("REFERENCE_APERTIUM_ENTRIES_SCANNED "+name+" "+str(n),flush=True));reference_giella.install_all(reserve_bytes=reserve,progress=lambda name,n:print("REFERENCE_GIELLA_ENTRIES_SCANNED "+name+" "+str(n),flush=True));reference_grammar.build(reference_grammar.acquire());reference_grambank.install();reference_cldf.install_all(reserve_bytes=reserve,progress=lambda name,n:print("REFERENCE_CLDF_FORMS_SCANNED "+name+" "+str(n),flush=True));reference_classical.install_all(reserve_bytes=reserve,progress=lambda name,n:print("REFERENCE_CLASSICAL_ENTRIES_SCANNED "+name+" "+str(n),flush=True));reference_syntax.install_all(reserve_bytes=reserve,progress=lambda name,n:print("REFERENCE_UD_TOKENS_SCANNED "+name+" "+str(n),flush=True));reference_parallel.install_all(reserve_bytes=reserve,progress=lambda name,n:print("REFERENCE_PARALLEL_PAIRS_SCANNED "+name+" "+str(n),flush=True));reference_thesaurus.build(reference_thesaurus.acquire());reference_conceptnet.build(reference_conceptnet.acquire(),reserve_bytes=reserve,progress=lambda n:print("REFERENCE_CONCEPTNET_ASSERTIONS_SCANNED "+str(n),flush=True));reference_wikipron.build(reference_wikipron.acquire(reserve_bytes=reserve),reserve_bytes=reserve,progress=lambda i,n:print("REFERENCE_WIKIPRON_ROWS_SCANNED "+str(i)+" "+str(n),flush=True));reference_dictionaria.install_all(reserve_bytes=reserve,progress=lambda name,n:print("REFERENCE_DICTIONARIA_ENTRIES_SCANNED "+name+" "+str(n),flush=True));reference_apics.install(reserve_bytes=reserve);reference_okwu.install(reserve_bytes=reserve);reference_etymdb.acquire(reserve_bytes=reserve);reference_etymdb.build(reserve_bytes=reserve,progress=lambda kind,n:print("REFERENCE_ETYMDB_RECORDS_SCANNED "+kind+" "+str(n),flush=True));reference_glottolog.acquire(reserve_bytes=reserve);reference_glottolog.build(reserve_bytes=reserve);reference_scripts.build(reference_scripts.acquire());reference_phonology.build(reference_phonology.acquire());reference_eldamo.acquire(reserve_bytes=reserve);reference_eldamo.build(reserve_bytes=reserve);reference_klingon.acquire(reserve_bytes=reserve);reference_klingon.build(reserve_bytes=reserve);reference_linku.acquire(reserve_bytes=reserve);reference_linku.build(reserve_bytes=reserve);reference_lojban.acquire(reserve_bytes=reserve);reference_lojban.build(reserve_bytes=reserve);reference_lensisku.acquire(reserve_bytes=reserve);reference_lensisku.build(reserve_bytes=reserve);reference_ido.acquire(reserve_bytes=reserve);reference_ido.build(reserve_bytes=reserve);reference_revo.acquire(reserve_bytes=reserve);reference_revo.build(reserve_bytes=reserve);reference_slq.acquire(reserve_bytes=reserve);reference_volapuk.acquire(reserve_bytes=reserve);reference_komusan.acquire(reserve_bytes=reserve);reference_komusan.build(reserve_bytes=reserve);reference_navi.acquire(reserve_bytes=reserve);reference_navi.build(reserve_bytes=reserve);reference_panlex.install_all(reserve_bytes=reserve,progress=lambda name,n:print("REFERENCE_PANLEX_PAIRS_AVAILABLE "+name+" "+str(n),flush=True));return
    if len(sys.argv)==3 and sys.argv[1]=='--neural-data' and sys.argv[2] in neural.PACKS:
        from deepthort_local.triad_job import verify_root_cap
        verify_root_cap(include_cpu=True)
        neural.acquire(root_default(),sys.argv[2]);return
    if len(sys.argv)==2 and sys.argv[1]=='--morphology-data':
        from deepthort_local.triad_job import verify_root_cap
        verify_root_cap(include_cpu=True)
        grammar.acquire_all(root_default());return
    if len(sys.argv)==2 and sys.argv[1]=='--indic-data':
        from deepthort_local.triad_job import verify_root_cap
        verify_root_cap(include_cpu=True)
        if not indic.ready(root_default()):raise ValueError('Indic dependency installation failed')
        indic.acquire(root_default());return
    if len(sys.argv)==2 and sys.argv[1]=='--multilingual-data':
        from deepthort_local.triad_job import verify_root_cap
        verify_root_cap(include_cpu=True)
        broad.acquire(root_default());return
    if len(sys.argv)==4 and sys.argv[1]=='--convert':
        from deepthort_local.triad_job import verify_root_cap
        from deepthort_local.translation_specialist import install_local
        verify_root_cap(include_cpu=True)
        pair=sys.argv[2]
        if pair not in PACKS:raise ValueError('Unsupported specialist pair')
        try:
            install_local(Path(sys.argv[3]),root_default(),pair)
        except ImportError:
            report_stage('native_conversion_dependency')
            raise
        except ValueError as exc:
            for filename in FINAL:
                if str(exc)=='Specialist pack file changed: '+filename:
                    report_stage('native_conversion_'+filename.lower().replace('.','_'))
                    break
            raise
        return
    p=argparse.ArgumentParser();p.add_argument('--pair',choices=INSTALL_PACKS,required=True);a=p.parse_args()
    print(json.dumps(install(a.pair),sort_keys=True),flush=True)
if __name__=='__main__':main()

