"""Prepared DSPy signature evaluation over existing local role callbacks.

No DSPy LM, external providers, model downloads, tools, serialization or
production instruction adoption. Evaluate actual replies, not repaired JSON.
"""
import json
from importlib.metadata import version
from .intelligence_evaluation import SEEDS,cases,score
from .structured_source import strict_json

VERSION='3.5.0'

def format_case(instruction,prompt):
    if version('dspy')!=VERSION:raise RuntimeError('Unexpected DSPy version')
    import dspy
    signature=dspy.Signature('request: str -> result: dict',instructions=instruction+
        '\nReturn the requested fields inside the result object; the outer JSON object contains only result.')
    from dspy.adapters.base import Prompt
    from dspy.lm15 import Message,TextPart
    rendered=dspy.JSONAdapter(use_native_function_calling=False).format(signature,[],{'request':prompt})
    if not isinstance(rendered,Prompt):raise ValueError('Unexpected DSPy prompt type')
    return local_messages(rendered,prompt,message_type=Message,text_type=TextPart)


def local_messages(rendered,prompt,*,message_type,text_type):
    """Translate DSPy 3.5 typed text-only Prompt to the existing local broker.
    
    No provider SDK, transport, serialization, tool call or continuation.
    Reject rather than discard unfamiliar message parts.
    """
    if (not isinstance(rendered.system,str) or not rendered.system.strip()
            or not isinstance(rendered.messages,tuple) or len(rendered.messages)!=1):
        raise ValueError('Expected DSPy system text and one user turn')
    user=rendered.messages[0]
    if (not isinstance(user,message_type) or user.role!='user'
            or user.continuation or not isinstance(user.parts,tuple) or not user.parts
            or any(not isinstance(part,text_type) or part.continuation
                   or not isinstance(part.text,str) for part in user.parts)):
        raise ValueError('Expected plain DSPy user text without tools or continuation')
    return checked_messages([{'role':'system','content':rendered.system},
                             {'role':'user','content':''.join(part.text for part in user.parts)}],prompt)

def checked_messages(messages,prompt):
    if not isinstance(messages,list) or len(messages)!=2:
        raise ValueError('Expected one system instruction and one user message')
    for row,role in zip(messages,('system','user')):
        if (not isinstance(row,dict) or set(row)!={'role','content'} or row['role']!=role
                or not isinstance(row['content'],str) or not row['content'].strip()):
            raise ValueError('Invalid structured prompt')
    if prompt not in messages[1]['content']:
        raise ValueError('Original evaluation request not preserved')
    return messages

def exact_result(reply):
    if not isinstance(reply,str):raise ValueError('Expected JSON text')
    value=strict_json(reply)
    if not isinstance(value,dict) or set(value)!={'result'} or not isinstance(value['result'],dict):
        raise ValueError('Expected exactly one result object')
    return value['result']

def compare_role(role,ask,*,format_prompt=format_case,cancelled=lambda:False):
    """Paired held-out comparison using the same role and unchanged metric.

    Explicit evaluation callback only; no optimizer adopts either output.
    """
    if role not in SEEDS:raise ValueError('Unknown role')
    if role=='multimedia':
        raise ValueError('Creative artifact comparison requires its own verified MIDI route')
    _,_,holdout=cases(role)
    baseline=[];structured=[];calls=0
    for example in holdout:
        prompt=example['input']
        messages=checked_messages(format_prompt(SEEDS[role],prompt),prompt)
        if cancelled():raise RuntimeError('Evaluation cancelled')
        reply=ask(role,SEEDS[role],prompt);calls+=1
        try:baseline_result=strict_json(reply)
        except (ValueError,TypeError):baseline.append(0.0)
        else:baseline.append(score(example,json.dumps(baseline_result,allow_nan=False))[0] if isinstance(baseline_result,dict) else 0.0)
        if cancelled():raise RuntimeError('Evaluation cancelled')
        reply=ask(role,messages[0]['content'],messages[1]['content']);calls+=1
        try:result=exact_result(reply)
        except (ValueError,TypeError):structured.append(0.0)
        else:structured.append(score(example,json.dumps(result,allow_nan=False))[0])
    return {'role':role,'baseline_scores':baseline,'structured_scores':structured,
            'baseline_mean':sum(baseline)/len(baseline),'structured_mean':sum(structured)/len(structured),
            'native_requests':calls,'heldout_cases':len(holdout),
            'improved_without_regression':sum(structured)>sum(baseline) and all(b>=a for a,b in zip(baseline,structured)),
            'production_changed':False,
            'model_weights_changed':False,'backend':'dspy_signature_comparison'}
