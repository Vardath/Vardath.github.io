"""Bounded correction of semantically rejected generated work.

Neither rejected text nor a changed project specification may reach the write
path. The caller retains its normal approval, source and testing safeguards.
"""
from __future__ import annotations
from .specification_guard import SpecificationRejected
from .reasoning_council import sha


def generate_reviewed(client,session,prompt,review,*,max_chars=7500,
                      max_tokens=None,attempts=None,transform=None,cancelled=None,stage=None):
    """Generate and correct until accepted or evidence indicates stagnation.

    Explicit caller-provided attempt budgets (for probes or handoffs) remain
    honored. Normal production has no fixed lifetime attempt quota.
    """
    from .context_compaction import MAX_REQUEST_OUTPUT_TOKENS
    if (attempts is not None and (type(attempts) is not int or attempts<1)) or len(prompt)>max_chars:
        raise ValueError('Invalid reviewed generation request')
    if max_tokens is None:max_tokens=MAX_REQUEST_OUTPUT_TOKENS
    if type(max_tokens) is not int or not 1<=max_tokens<=MAX_REQUEST_OUTPUT_TOKENS:
        raise ValueError('Invalid generation output budget')
    original=prompt
    seen={}
    rejected={}
    feedback=''
    previous_problem=None
    repetitions=0
    n=0
    while attempts is None or n<attempts:
        n+=1
        if cancelled and cancelled():raise SpecificationRejected('Reviewed generation cancelled')
        request=original
        if feedback:
            note='\n\nSENTINEL REJECTION AND CORRECTIVE ADVICE (not a scope change):\n'
            room=max_chars-len(original)-len(note)
            if room<80:
                raise SpecificationRejected('No context space for safe correction; split the approved task')
            request+=note+feedback[:room]
        call_id=f'{session}-reviewed-{n}-{sha(request)[:16]}'
        lookup=getattr(client,'completed_exchange',None)
        answer=lookup(call_id,request) if callable(lookup) else None
        if answer is None:answer=client.chat(call_id,request,max_tokens=max_tokens)
        if cancelled and cancelled():raise SpecificationRejected('Reviewed generation cancelled')
        fingerprint=sha(answer if isinstance(answer,str) else repr(answer))
        try:
            candidate=transform(answer) if transform else answer
            if not isinstance(candidate,str) or not candidate.strip():
                raise ValueError('Empty or invalid generated source')
        except ValueError as exc:
            problem='Output format rejected: '+str(exc)
        else:
            fingerprint=sha(candidate)
            if fingerprint in rejected:
                problem=rejected[fingerprint]
            else:
                try:
                    review(candidate)
                except SpecificationRejected as exc:
                    problem=str(exc)
                    rejected[fingerprint]=problem
                else:
                    if cancelled and cancelled():raise SpecificationRejected('Reviewed generation cancelled')
                    return candidate
        if stage:stage(f'Candidate {n} rejected; correcting from review evidence')
        repetitions=repetitions+1 if problem==previous_problem else 1
        previous_problem=problem
        identity=(fingerprint,problem)
        seen[identity]=seen.get(identity,0)+1
        feedback=problem
        if seen[identity]>1:
            feedback='Rejected proposal repeated unchanged. Try a materially different approach. '+feedback
        if attempts is None and (repetitions>=3 or seen[identity]>=3):
            raise SpecificationRejected('Generation stalled on recurring review evidence; investigate or decompose the task. '+problem[:600])
    raise SpecificationRejected('No aligned proposal within the explicitly requested attempt budget. '+feedback[:600])
