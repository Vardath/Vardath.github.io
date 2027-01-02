from unittest.mock import patch
import json
from deepthort_local import translation_specialist as specialist
from deepthort_local import translation_multilingual as broad
from deepthort_local import translation_indic as indic
from deepthort_local import translation_modern_morphology as grammar
from deepthort_local import translation_neural as neural
def installed_acquisition(pairs):
    """Actual installed Tk Send and capped child; synthetic dialog choices only."""
    from contextlib import ExitStack
    from time import monotonic,sleep
    import desktop_app
    from deepthort_local import translation_specialist_dialog as dialog
    from deepthort_local.memory_observer import MemoryObserver
    base=specialist.root_default()
    if len(set(pairs))!=len(pairs) or not pairs or not all(pair in (broad.PACK,indic.PACK,grammar.PACK,*neural.PACKS) or pair in specialist.PACKS for pair in pairs):raise ValueError('Unexpected translation pack')
    # A restored model is still verified by the normal installed acquisition workflow.
    from deepthort_local.triad_profiles import runtime_path
    import subprocess
    restored={pair:subprocess.run([str(runtime_path(base.parent.parent)), '-I', str(base.parent.parent/'install_translation_specialist.py'), '--verify', pair], cwd=base.parent.parent, capture_output=True, text=True).returncode==0 for pair in pairs}
    actual=dialog.supervised
    decisions=[True]*len(pairs);reviews=[];receipts=[];responses=[]
    def approve(title,text,**kwargs):
        if title!='Review local translation pack' or not decisions:raise RuntimeError('Unexpected approval')
        reviews.append({'accepted':decisions[0],'text':text})
        return decisions.pop(0)
    def observe(*args):
        try:result=actual(*args)
        except Exception as error:
            # Owned synthetic fixed-pack test: bounded known stage error only.
            detail=str(error)
            if not __import__('re').fullmatch(r'Approved installation failed at [a-z_]+ \(exit -?[0-9]+\)',detail):
                detail=type(error).__name__
            print('CI_PACK_ACQUISITION_FAILURE '+json.dumps({'pair':args[2],'detail':detail}),flush=True)
            raise
        receipts.append(result);return result
    with ExitStack() as stack:
        stack.enter_context(patch.object(MemoryObserver,'start_duty',lambda *a,**kw:None))
        for name in ('_refresh_inventory','_auto_start_if_installed','_start_sentinel','_start_approved_process_host',
                     '_scheduler','_automatic_tool_tick','_tool_probe_tick','_project_work_tick','_poll_server','_council_tick',
                     '_plain_model_status_tick','_process_snapshot','_refresh_janus_view'):
            stack.enter_context(patch.object(desktop_app.DeepThorTDesktop,name,lambda *a,**kw:None))
        stack.enter_context(patch.object(desktop_app.messagebox,'askyesno',approve))
        stack.enter_context(patch.object(dialog,'supervised',side_effect=observe))
        app=desktop_app.DeepThorTDesktop();stack.callback(app._quit)
        app.update();view=app._simple_view
        if not view.visible or not view.frame.winfo_ismapped():raise RuntimeError('Installed simple chat is not visible')
        unrelated=app.conversations.submit('separate-specialist-fixture','(general)','chat','Unrelated synthetic prompt')
        send=next(w for w in view.chat.composer.master.winfo_children() if w.winfo_class()=='Button' and w.cget('text')=='Send')
        callback_errors=[]
        app.report_callback_exception=lambda kind,error,trace:callback_errors.append(kind.__name__)
        for i,brief in enumerate('Install modern morphology pack' if pair==grammar.PACK else 'Install Indic translation pack' if pair==indic.PACK else 'Install multilingual translation pack' if pair==broad.PACK else 'Install Hy-MT3 translator' if pair=='hymt3' else 'Install TranslateGemma translator' if pair=='translategemma' else 'Install translation pack '+pair for pair in pairs):
            view.chat.composer.insert('1.0',brief);send.invoke();app.update()
            end=monotonic()+40*60
            while app.installing and monotonic()<end:
                app.update();sleep(.1)
            if app.installing:
                if app.install_process:app.install_process.terminate()
                raise RuntimeError('Installed acquisition did not finish')
            app._handle_events();app.update()
            rows=[r for r in app.conversations.thread(app.current_chat) if r['prompt']==brief]
            if callback_errors or len(rows)!=1 or rows[0]['state']!='responded' or not rows[0]['response'] or rows[0]['response'] not in view.chat.transcript.get('1.0','end-1c'):
                raise RuntimeError('Pack result was not persisted and displayed')
            responses.append(rows[0]['response'])
        print('CI_PACK_ACQUISITION_SUMMARY '+json.dumps({
            'remaining_approvals':len(decisions),'decisions':[r['accepted'] for r in reviews],
            'pairs':[r['pair'] for r in receipts],'downloaded':[r['downloaded'] for r in receipts],
            'verified_responses':['Verified' in text for text in responses],
            'unrelated_state':app.conversations.get(unrelated)['state'],
            'jobs':len(app.jobs.items(app._project_key()))}),flush=True)
        if (decisions or [r['pair'] for r in receipts]!=list(pairs)
                or any('Verified' not in text for text in responses)
                or app.conversations.get(unrelated)['state']!='pending' or app.jobs.items(app._project_key())):
            raise ValueError('Installed pack approval or queue isolation failed')
        if any(dialog.checked_receipt(pair,row)!=row or (restored[pair] and row['downloaded']) for pair,row in zip(pairs,receipts,strict=True)):raise ValueError('Unexpected pinned model install receipt')
        from deepthort_local.triad_profiles import runtime_path
        import subprocess
        for pair in pairs:
            verify=subprocess.run([str(runtime_path(base.parent.parent)), '-I', str(base.parent.parent/'install_translation_specialist.py'), '--verify', pair], cwd=base.parent.parent, capture_output=True, text=True)
            if verify.returncode:raise RuntimeError('Pinned native pack verification failed: '+str(verify.returncode))
    return {'decisions':[r['accepted'] for r in reviews],'pairs':[r['pair'] for r in receipts],
            'receipts':receipts,'responses':responses,
            'composer_results_persisted_and_painted':True,'live_accounts_used':False}
