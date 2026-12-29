"""Dedicated resident CPU OpenVINO worker. No model download or remote inference."""
import sys
from pathlib import Path
# -I excludes CWD and script directory. Add only this trusted application root.
sys.path.insert(0,str(Path(__file__).resolve().parent))
import os
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler,HTTPServer
from importlib.metadata import version
from deepthort_local.triad_profiles import ROOT,ALL_PROFILES as PROFILES,RUNTIME_VERSION,model_path,installed_files
from deepthort_local.inference_metrics import measured,runtime_counts
from deepthort_local.triad_job import verify_root_cap
from deepthort_local.triad_errors import native_error,worker_error_code,native_generation_hint,native_generation_source,synthetic

def probe():
    from deepthort_local.native_offline import disable_openvino_telemetry
    disable_openvino_telemetry()
    import openvino as ov
    import openvino_genai as genai
    import numpy as np
    if version('openvino-genai')!=RUNTIME_VERSION:raise RuntimeError('Incorrect installed OpenVINO GenAI version')
    core=ov.Core()
    # available_devices probes every registered plugin, including Intel GPU.
    # On this Windows machine its OpenCL loader is incompatible. Ask for CPU
    # explicitly instead; actual CPU compilation below proves availability.
    device=core.get_property('CPU','FULL_DEVICE_NAME')
    print('Native CPU device:',device,'ISA ceilings:',os.environ.get('OV_CPU_MAX_ISA','native'),os.environ.get('ONEDNN_MAX_CPU_ISA','native'),flush=True)
    x=ov.opset13.parameter([1],ov.Type.f32)
    graph=ov.Model([ov.opset13.add(x,x)],[x])
    compiled=core.compile_model(graph,'CPU',{'INFERENCE_NUM_THREADS':1,'NUM_STREAMS':1})
    out=next(iter(compiled([np.array([2],dtype=np.float32)]).values()))
    if float(out[0])!=4:raise RuntimeError('CPU runtime numerical probe failed')
    if not hasattr(genai,'ChatHistory'):raise RuntimeError('OpenVINO GenAI ChatHistory API missing')
    print('OpenVINO GenAI',version('openvino-genai'),'CPU numerical preflight passed',flush=True)

# Full V8 scheduler restored for the authorized 40% resource trial.
from deepthort_local.context_compaction import NATIVE_CONTEXT_TOKENS
MAX_CONTEXT_TOKENS=NATIVE_CONTEXT_TOKENS
KV_BLOCKS=256
PREFILL_BATCH_TOKENS=128
MEMORY_PREFILL_BATCH_TOKENS=32
RECEPTIONIST_PREFILL_BATCH_TOKENS=32
IMPLEMENTATION_PREFILL_BATCH_TOKENS=32
REVIEWER_PREFILL_BATCH_TOKENS=32

def bounded_scheduler(genai,blocks=KV_BLOCKS,*,role=None):
    # Explicit cache block ceiling rather than the latency-oriented default
    # scheduler with unlimited prefill batch and persistent prefix cache.
    cfg=genai.SchedulerConfig()
    cfg.max_num_seqs=1
    # Limit transient prefill work on the resident memory worker without
    # cutting its context or raising the shared commit limit.
    cfg.max_num_batched_tokens=(MEMORY_PREFILL_BATCH_TOKENS if role=='memory'
                                else RECEPTIONIST_PREFILL_BATCH_TOKENS if role=='receptionist'
                                else IMPLEMENTATION_PREFILL_BATCH_TOKENS if role=='implementation'
                                else REVIEWER_PREFILL_BATCH_TOKENS if role=='sentinel'
                                else PREFILL_BATCH_TOKENS)
    cfg.num_kv_blocks=blocks
    cfg.cache_size=0
    cfg.enable_prefix_caching=False
    return cfg

def final_text(role,answer):
    if not isinstance(answer,str):raise ValueError('Native model did not return text')
    answer=answer.strip()
    # Reasoning-capable checkpoints may return their private scratch work
    # before a real final answer. Preserve genuine final text; never invent
    # a result or treat an unfinished reasoning block as a successful reply.
    if role in ('janus','sentinel','receptionist'):
        if '</think>' in answer and (role=='janus' or answer.startswith('<think>') or answer.startswith('</think>')):
            answer=answer.split('</think>',1)[1].strip()
        elif answer.startswith('<think>'):
            raise ValueError('Model exhausted its reasoning budget before a final answer')
    if not answer:raise ValueError('Empty model response')
    return answer

def model_messages(role,messages):
    # Only SmolLM3 receives its documented system-level mode flag.
    # Copy inputs so the durable user specification and caller history
    # are never modified. Keep existing system instructions intact.
    from deepthort_local.agent_doctrine import bind_messages
    result=bind_messages(role,messages)
    if role=='janus':
        if result and result[0]['role']=='system':
            result[0]['content'] += '\n/no_think'
        else:
            result.insert(0,{'role':'system','content':'/no_think'})
    return result

def thinking_enabled(role,tokens):
    # No role has a chain-of-thought prerequisite. The dedicated front uses
    # Qwen's explicit direct-answer template; Granite reviews directly.
    return False

# A bounded grammar constrains syntax, not the semantic tool decision.
# Both rank-recall and none are reachable; no record ID or result is supplied.
MEMORY_SELECTION_GRAMMAR = r'root ::= "{\"operation\":" ("\"rank-recall\"" | "\"none\"") "}"'

def scoped_memory_selection(role,messages):
    if role!='memory' or len(messages)!=2:return False
    from deepthort_local.role_library import RECALL_GUIDANCE
    return (messages[0]=={'role':'system','content':RECALL_GUIDANCE}
            and messages[1]['role']=='user'
            and messages[1]['content'].startswith('Choose the next operation for this request: rank '))


def native_properties(role,logical_processors):
    from deepthort_local.resource_policy import native_role_threads
    # Use read-only IR mapping for the production and planning/review roles.
    # Hosted five-role evidence showed the coding generation's first private
    # allocation succeeded but its later allocation saturated the shared job.
    # Mapping the two idle non-memory checkpoints reduces avoidable private
    # copies; smaller coding prefill chunks target transient allocation.
    # Browser authoring also encountered reviewer allocation refusals.
    # Keep the proven memory worker, context, output and hard caps unchanged.
    return {'INFERENCE_NUM_THREADS':native_role_threads(role,logical_processors),
            'NUM_STREAMS':1,'ENABLE_MMAP':role in ('implementation','janus','sentinel','receptionist')}


def owned_front_failure_detail(role,messages,error):
    # Only the public, fixed synthetic Windows test may expose the exact
    # runtime assertion. Ordinary user and local requests stay classified.
    if (role!='receptionist' or os.environ.get('GITHUB_ACTIONS')!='true'
            or os.environ.get('RUNNER_OS')!='Windows'
            or os.environ.get('COBBLE_CI_TRACE_MEMORY_JOBS')!='1'):
        return None
    packet=messages[-1].get('content','') if messages else ''
    if not (packet.startswith('You are Cobble’s receptionist. ')
            and (('Verification label IRIS-729; waiting for independent verification.' in packet
                  and 'Receptionist, what did the recorded job report as its verification label?' in packet)
                 or 'What if my fantasy story takes place in an underwater city? How could bells help the inhabitants?' in packet)):
        return None
    return str(error)[:1500]


class Engine:
    def __init__(self,role,context=MAX_CONTEXT_TOKENS):
        from deepthort_local.native_offline import disable_openvino_telemetry
        disable_openvino_telemetry()
        import openvino_genai as genai
        diagnostic=os.environ.get('COBBLE_CI_DISTINCT_MEMORY_INSTANCE')
        selected_path=None;self.diagnostic_checkpoint_revision=None
        if diagnostic is not None:
            from ci_native_distinct_memory import diagnostic_profile
            selected_path,self.diagnostic_checkpoint_revision=diagnostic_profile(role,ROOT,diagnostic)
        if selected_path is None:installed_files(role)
        if version('openvino-genai')!=RUNTIME_VERSION:raise RuntimeError('OpenVINO runtime version mismatch')
        self.genai=genai
        self.role=role
        from deepthort_local.kv_cache_policy import profile
        self.cache_profile=profile(role,context)
        self.lock=threading.Lock()
        # Native IR directory only. No GGUF, remote code, or runtime fallback.
        properties=native_properties(role,os.cpu_count() or 1)
        if selected_path is not None:properties['ENABLE_MMAP']=True
        threads=properties['INFERENCE_NUM_THREADS']
        # All three replacement checkpoints use conventional attention.
        # Retain the shared worker-memory cap and explicit cache bounds.
        scheduler=bounded_scheduler(genai,self.cache_profile.blocks,role=role)
        properties['scheduler_config']=scheduler
        properties['KV_CACHE_PRECISION']='u8'
        self.pipe=genai.LLMPipeline(str(selected_path if selected_path is not None else model_path(role)),'CPU',**properties)
        print('Native profile:',role,threads,'CPU threads; bounded scheduler;',
              'KV blocks',self.cache_profile.blocks,'prefill batch',scheduler.max_num_batched_tokens,
              'context limit',self.cache_profile.context,
              'weight mapping',properties['ENABLE_MMAP'],flush=True)
        self.tokenizer=self.pipe.get_tokenizer()
        print('Resident native OpenVINO CPU model ready:',role,flush=True)

    def generate_raw(self,messages,tokens,*,memory_final_retry=False):
        from deepthort_local.context_compaction import fit_native_output
        def prepare(current):
            self.failure_stage='chat_template'
            history=self.genai.ChatHistory()
            for message in model_messages(self.role,current):history.append(message)
            if self.role in ('janus','receptionist'):
                history.set_extra_context({'enable_thinking':thinking_enabled(self.role,tokens)})
            rendered=self.tokenizer.apply_chat_template(history,add_generation_prompt=True)
            self.failure_stage='tokenization'
            encoded=self.tokenizer.encode(rendered,add_special_tokens=False)
            self.failure_stage='context_preflight'
            return history,int(encoded.input_ids.shape[-1])
        self.last_generation={}
        self.failure_stage='context_preflight'
        requested=tokens
        history,count,removed,tokens=fit_native_output(messages,tokens,self.cache_profile.context,prepare)
        if tokens!=requested:
            print('Native context allocation:',self.role,'window',self.cache_profile.context,
                  'input',count,'requested output',requested,'admitted output',tokens,flush=True)
        if removed:print('Native context compacted:',removed,'historical exchanges omitted;',count,'input tokens',flush=True)
        self.failure_stage='generation_configuration'
        config=self.genai.GenerationConfig()
        config.max_new_tokens=tokens
        config.do_sample=False
        config.num_beams=1
        if scoped_memory_selection(self.role,messages):
            # Repeated unconstrained text is not a usable library choice.
            # XGrammar masks incompatible tokens, while native inference
            # chooses between the two legitimate operations. The caller
            # still must check the actual selection and real rank evidence.
            config.structured_output_config=self.genai.StructuredOutputConfig(
                grammar=MEMORY_SELECTION_GRAMMAR)
        elif self.role in ('janus','sentinel','implementation','receptionist'):
            from deepthort_local.chat_action_router import typed_generation_schema
            # The conversational receptionist is unconstrained except for an
            # explicit internal translation fragment. Its independent review
            # must use the same typed status contract as the planner.
            from deepthort_local.book_translation import TRANSLATION_PREFIX
            scoped_review=(self.role=='receptionist' and any(
                m.get('role')=='user' and isinstance(m.get('content'),str)
                and m['content'].startswith(TRANSLATION_PREFIX)
                for m in messages[-1:]))
            schema=typed_generation_schema(messages) if self.role!='receptionist' or scoped_review else None
            if schema:
                config.structured_output_config=self.genai.StructuredOutputConfig(json_schema=schema)
        if memory_final_retry:
            if self.role!='memory':raise ValueError('Recovery is scoped to memory')
            # Allow the model an opening past the observed one-token blank.
            # A native stop is only a hypothesis; exact answer checks still apply.
            config.min_new_tokens=min(2,tokens)
        # Tokenized preflight is for length only; generate uses native history.
        with measured(ROOT/'state',self.role,'native',budget_tokens=tokens,input_tokens=count,omitted_exchanges=removed) as metrics:
            self.failure_stage='native_generation'
            try:
                out=self.pipe.generate(history,config)
            except Exception as failure:
                if self.role in ('memory','receptionist'):
                    detail=owned_front_failure_detail(self.role,messages,failure)
                    if detail is not None:
                        print('CI_RECEPTIONIST_NATIVE_DETAIL '+json.dumps(detail,ensure_ascii=True),flush=True)
                # Only classified hint, token counts and native source category;
                # never log user prompts or unrestricted runtime exception text.
                print('Native generation observation:',self.role,native_generation_hint(failure),
                      count,tokens,self.cache_profile.blocks,
                      native_generation_source(failure) or 'unknown',flush=True)
                raise
            self.failure_stage='generation_receipt'
            observed=runtime_counts(out)
            metrics.update(observed)
            generated=observed.get('generated_tokens')
            self.last_generation={'admitted_output_tokens':tokens,'generated_tokens':generated,
                                  'finish_reason':'length' if generated is not None and generated>=tokens else 'stop',
                                  'budget_observed':generated is not None}
            self.failure_stage='response_extraction'
            texts=out.texts
            raw=texts[0] if texts else None
            if not isinstance(raw,str) or not raw.strip():
                if self.role=='memory':
                    shape=('no_candidates' if not texts else 'non_text' if not isinstance(raw,str)
                           else 'empty_text' if not raw else 'whitespace_only')
                    print('Native empty observation: memory',shape,count,tokens,
                          generated if generated is not None else 'unknown',
                          self.cache_profile.blocks,flush=True)
                if not texts:
                    return texts[0]  # Preserve the runtime's existing missing-candidate error.
                raise RuntimeError('Native inference produced no text')
        return raw

    def generate(self,messages,tokens,*,memory_final_retry=False):
        raw=(self.generate_raw(messages,tokens,memory_final_retry=True)
             if memory_final_retry else self.generate_raw(messages,tokens))
        self.failure_stage='final_answer'
        # Plain roles return final answers directly. Ignore a complete
        # outer scratch block when a native template emits one anyway.
        return final_text(self.role,raw)

def smoke_result(role,raw):
    """Runtime availability is distinct from strict answer correctness."""
    if not isinstance(raw,str) or not raw.strip():
        raise RuntimeError('Native inference produced no text')
    try:
        answer=final_text(role,raw)
        exact=answer.strip() in ('4','4.')
    except ValueError:
        exact=False
    return {'role':role,'native_generation':'passed',
            'exact_arithmetic_reply':'passed' if exact else 'failed'}

def serve(role,port,key,context=MAX_CONTEXT_TOKENS):
    engine=Engine(role,context)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def setup(self):
            self.request.settimeout(30)
            super().setup()
        def reply(self,status,body):
            data=json.dumps(body).encode()
            try:
                self.send_response(status);self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
            except (ConnectionError,TimeoutError):
                # Abandoned loopback connections are not native inference failures.
                self.close_connection=True
        def authorized(self):
            return secrets.compare_digest(self.headers.get('Authorization',''),'Bearer '+key)
        def do_GET(self):
            if not self.authorized():return self.reply(403,{'error':'Unauthorized'})
            if self.path!='/health':return self.reply(404,{'error':'Not found'})
            health={'status':'ok','role':role,'pid':os.getpid(),'backend':'native-openvino-ir-cpu',
                'context_tokens':engine.cache_profile.context,'kv_blocks':engine.cache_profile.blocks}
            if engine.diagnostic_checkpoint_revision is not None:
                health['diagnostic_checkpoint_revision']=engine.diagnostic_checkpoint_revision
            self.reply(200,health)
        def do_POST(self):
            if not self.authorized():return self.reply(403,{'error':'Unauthorized'})
            if self.path!='/v1/chat/completions':return self.reply(404,{'error':'Not found'})
            messages=None
            engine.failure_stage='request_validation'
            try:
                n=int(self.headers.get('Content-Length','0'))
                from deepthort_local.context_compaction import MAX_TRANSPORT_BYTES
                if not 1<=n<=MAX_TRANSPORT_BYTES:raise ValueError('Invalid request length')
                body=json.loads(self.rfile.read(n))
                from triad_server import validate,memory_final_recovery
                selected,messages,tokens=validate({'model':'deepthort-triad','triad_role':body['model'],
                    'messages':body['messages'],'max_tokens':body['max_tokens'],'stream':body.get('stream',False)},role)
                if selected!=role:raise ValueError('Wrong worker role')
                with engine.lock:
                    answer=engine.generate(messages,tokens,memory_final_retry=memory_final_recovery(body,role))
                    generation=dict(engine.last_generation)
                self.reply(200,{'model':role,'choices':[{'message':{'role':'assistant','content':answer},
                    'finish_reason':generation.get('finish_reason','stop')}],'generation':generation})
            except Exception as e:
                code=worker_error_code(e,role,engine.failure_stage)
                detail=str(e)[:500] if synthetic(role,messages) else type(e).__name__
                # Fixed stage labels and exception class only for real requests.
                print('Native inference failure:',role,code,engine.failure_stage,detail,flush=True)
                self.reply(500,{'error':code,'code':code,'detail':detail})
    # Each model has one dedicated process; execute generation on the main
    # interpreter thread, as in the passing installer smoke test. The broker
    # owns asynchronous health/status and serial request admission.
    with HTTPServer(('127.0.0.1',port),Handler) as server:server.serve_forever()

def main():
    from deepthort_local.win_cpu_cap import suppress_native_error_dialogs
    suppress_native_error_dialogs()
    verify_root_cap()
    import faulthandler
    faulthandler.enable()
    args=sys.argv[1:]
    if args==['--probe']:probe();return
    # The fixed numerical --probe above is also used under the installer's
    # exclusive lease. Its standalone launch coordination is separate.
    # Serving and model smoke hold their own read lease even if the broker
    # or diagnostic parent terminates while this process is still alive.
    from deepthort_local.intelligence_mode_readiness import runtime_read_guard
    with runtime_read_guard(ROOT):
        if len(args)==2 and args[0]=='--smoke' and args[1] in PROFILES:
            engine=Engine(args[1])
            # A nonempty real generation proves the runtime executes, not that
            # the checkpoint follows instructions. Never fabricate the expected 4.
            raw=engine.generate_raw([{'role':'user','content':'What is 2 + 2? Answer only with the number.'}],16)
            result=smoke_result(args[1],raw)
            print('Synthetic reply:',raw[:500],flush=True)
            print('TRIAD_SMOKE_RESULT '+json.dumps(result,sort_keys=True),flush=True)
            if result['exact_arithmetic_reply']!='passed':
                print('QUALITY WARNING: exact arithmetic reply failed; native generation passed. Continue installation, then run strict role acceptance.',flush=True)
            return
        if len(args) not in (3,4) or args[0] not in PROFILES or not args[1].isdigit() or len(args[2])!=64:
            raise SystemExit('Use supervised Triad broker')
        context=MAX_CONTEXT_TOKENS
        if len(args)==4:
            from deepthort_local.kv_cache_policy import valid_context
            if not args[3].isdigit() or not valid_context(args[0],int(args[3])):
                raise SystemExit('Invalid supervised cache profile')
            context=int(args[3])
        serve(args[0],int(args[1]),args[2],context)
if __name__=='__main__':main()
