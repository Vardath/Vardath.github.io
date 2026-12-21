"""Bounded error classification for native worker, broker and fixed acceptance."""
import json
import re
from urllib.error import HTTPError

CODES=frozenset(('memory_pressure','context_limit','native_error','native_generation_error','invalid_request','transport_error','worker_exit','reasoning_budget','empty_answer','worker_busy'))
WORDS={'implementation':'CODE_READY','janus':'PLAN_READY','sentinel':'REVIEW_READY'}

def synthetic(role,messages):
    return messages==[{'role':'user','content':'Return exactly '+WORDS.get(role,'')+' and nothing else.'}]

def native_error(error):
    text=str(error).casefold()
    if isinstance(error,MemoryError) or any(x in text for x in (
        'bad_alloc','out of memory','not enough memory','insufficient memory',
        'cannot allocate memory','failed to allocate','allocation failed',
        'not enough storage','commitment limit','paging file is too small')):
        return 'memory_pressure'
    if text=='native inference produced no text':return 'empty_answer'
    # Exact local validation messages only; never expose generated text.
    if isinstance(error,ValueError):
        if text in ('sentinel reasoning budget ended without completed thought block',
                    'model exhausted its reasoning budget before a final answer'):
            return 'reasoning_budget'
        if text=='empty model response':return 'empty_answer'
    if re.search(r'exceeds \d+-token triad profile',text) or text=='active input fills native context; use indexed planning':return 'context_limit'
    return 'native_error'

def worker_error_code(error,role,stage):
    code=native_error(error)
    if code=='native_error' and role=='receptionist' and stage=='native_generation' and isinstance(error,RuntimeError):
        return 'native_generation_error'
    return code

NATIVE_GENERATION_HINTS=frozenset((
    'allocator', 'kv_cache_capacity', 'infer_request_busy', 'cancelled',
    'tensor_shape', 'kernel_or_plugin', 'unclassified',
))


def native_generation_hint(error):
    """Return a fixed hint, never native text or a retry decision."""
    text=str(error).casefold()[:4096]
    patterns=(
        ('allocator', ('bad_alloc','out of memory','not enough memory','allocation failed',
                       'failed to allocate','commitment limit','paging file is too small')),
        ('kv_cache_capacity', ('not enough free blocks','no free blocks','out of kv cache',
                               'kv cache is full','not enough kv cache')),
        ('infer_request_busy', ('infer request is busy','inferrequest is busy','request is busy')),
        ('cancelled', ('inference was cancelled','inference was canceled','infer_cancelled')),
        ('tensor_shape', ('incompatible shape','incompatible tensor','shape mismatch','invalid tensor shape')),
        ('kernel_or_plugin', ('could not execute a primitive','could not create a primitive',
                              'unsupported primitive','plugin exception')),
    )
    for hint, terms in patterns:
        if any(term in text for term in terms):
            return hint
    return 'unclassified'


# Native source locations are useful to match a failure against the pinned
# runtime. Do not log its exception text, paths, or assertion expression.
_NATIVE_SOURCE_FILES=frozenset((
    'continuous_batching_pipeline.cpp', 'continuous_batching_pipeline_impl.cpp',
    'llm_pipeline.cpp', 'llm_pipeline_impl.cpp', 'scheduler.cpp',
    'block_manager.cpp', 'cache_manager.cpp', 'sequence_group.cpp',
    'sampler.cpp', 'infer_request.cpp', 'compiled_model.cpp',
))


def native_generation_source(error):
    for name,line in re.findall(r'(?:/|\\|\bat )([a-z_]+\.cpp):([1-9][0-9]{0,5})(?=[:\s]|$)',
                                str(error)[:4096].casefold()):
        if name in _NATIVE_SOURCE_FILES:
            return name+':'+line
    return None


class WorkerFailure(RuntimeError):
    def __init__(self,code,detail=''):
        self.code=code if code in CODES else 'transport_error'
        self.detail=str(detail)[:500]
        super().__init__(self.code+(': '+self.detail if self.detail else ''))

def http_failure(error,*,include_detail=False):
    try:
        obj=json.loads(error.read(4096))
        if not isinstance(obj,dict):raise ValueError('not object')
        code=obj.get('code','transport_error')
        detail=obj.get('detail','') if include_detail else ''
        return WorkerFailure(code,detail if isinstance(detail,str) else '')
    except (ValueError,OSError,TypeError):
        return WorkerFailure('transport_error','HTTP '+str(error.code))

def error_record(error):
    if isinstance(error,WorkerFailure):return {'code':error.code,'detail':error.detail}
    if isinstance(error,HTTPError):return {'code':'transport_error','detail':'HTTP '+str(error.code)}
    # No arbitrary exception text from real project requests.
    return {'code':'transport_error','detail':type(error).__name__[:80]}


CONVERSATION_FAILURES={
    'memory_pressure':'Native memory allocation failed.',
    'worker_busy':'The inference worker is temporarily occupied.',
    'context_limit':'The active input does not fit the native context window; indexed planning may be required.',
    'native_error':'Native inference failed; inspect the classified worker log and inference stage.',
    'native_generation_error':'The receptionist native generation failed; inspect the classified runtime observation.',
    'invalid_request':'The local inference request could not be validated.',
    'transport_error':'The local inference response could not be verified.',
    'worker_exit':'The selected inference worker is no longer available.',
    'reasoning_budget':'The model did not finish its reasoning and return a final answer.',
    'empty_answer':'The model returned no final answer.',
}
def conversation_failure(error):
    code=error.code if isinstance(error,WorkerFailure) else 'transport_error'
    return code+': '+CONVERSATION_FAILURES[code]+' Original request retained for retry.'
