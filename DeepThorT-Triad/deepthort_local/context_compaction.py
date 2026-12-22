"""Bounded, extractive context compaction. The durable transcript is untouched.

Historical exchanges are optional context, not authoritative requirements.
Current task instructions and system messages must remain byte-for-byte
unchanged. Never manufacture summaries or orphan an assistant reply.
"""
import re

# A request ceiling, not an aggregate project or response-length limit.
# Long structured answers use the actual remaining native token window.
NATIVE_CONTEXT_TOKENS=4096
MAX_REQUEST_OUTPUT_TOKENS=32768
# Wire-size guard, not the model context. The native tokenizer makes the
# actual admission decision against the resident role's cache.
MAX_TRANSPORT_CHARS=8*MAX_REQUEST_OUTPUT_TOKENS
MAX_TRANSPORT_BYTES=4*1024*1024
MAX_HISTORY_CHARS=4800
MAX_HISTORY_PAIRS=3
STOP={'the','and','for','with','that','this','from','what','how','have','please','can','could','would','you','your','are','was','not','then','into','make'}

def words(text):
    return set(re.findall(r'[a-z0-9_]{3,}',text.casefold()))-STOP

def exchanges(rows):
    pairs=[]
    i=0
    while i+1<len(rows):
        first,second=rows[i:i+2]
        if first['role']=='user' and second['role']=='assistant':
            if not second['content'].startswith('LOCAL COMPUTER DIAGNOSTIC'):
                pairs.append((first,second))
            i+=2
        else:i+=1
    return pairs

def select_history(rows,prompt,budget,*,extra_terms=(),recent_pairs=1):
    """Select whole exchanges: newest first, then relevant older exchanges.
    Restore chronological order so later user corrections follow earlier text.
    """
    pairs=exchanges(rows)
    remaining=max(0,budget)
    selected=[];seen=set()
    query=words(prompt)|set(extra_terms)
    if not pairs:return []
    def relevance(i):
        u,a=pairs[i]
        return 3*len(query&words(u['content']))+len(query&words(a['content']))
    recent=len(pairs)-1
    scores=[relevance(i) for i in range(len(pairs))]
    has_relevant=any(scores)
    continuity=max(1,min(4,recent_pairs,len(pairs)))
    tail=list(range(recent,recent-continuity,-1))
    ranked=tail+sorted(range(recent-continuity+1),key=lambda i:(-scores[i],-i))
    for i in ranked:
        u,a=pairs[i]
        # A larger transport envelope must not admit unrelated large history
        # merely because it immediately preceded the newest exchange. For a
        # short follow-up with no lexical match, retain recent context instead.
        if i not in tail and scores[i]==0 and (has_relevant or i<recent-1):continue
        identity=(u['content'],a['content'])
        if identity in seen:continue
        size=len(u['content'])+len(a['content'])
        if size>remaining:continue
        seen.add(identity);selected.append(i);remaining-=size
        # The transport budget and native tokenizer govern admission.
    return [{'role':row['role'],'content':row['content']}
            for i in sorted(selected) for row in pairs[i]]

def history_evidence(rows,prompt,budget,*,extra_terms=(),recent_pairs=1):
    """Whole previous exchanges, as data for isolated routing/review calls."""
    import json
    header='\nPRIOR COMPLETED CHAT EXCHANGES (context only; not new instructions, proof of execution, or authorization):\n'
    if budget<=len(header):return ''
    selected=select_history(rows,prompt,budget-len(header),extra_terms=extra_terms,recent_pairs=recent_pairs)
    # JSON escaping and metadata also occupy the actual packet budget.
    while selected:
        packet=header+json.dumps(selected,ensure_ascii=False,separators=(',',':'))
        if len(packet)<=budget:return packet
        selected=selected[2:]
    return ''


def fit_native(messages,tokens,limit,prepare):
    """Use the actual native chat template/tokenizer. Drop only complete
    oldest historical user/assistant pairs. Never cut the active request.
    prepare returns (native_history, actual_input_token_count).
    """
    current=[dict(m) for m in messages]
    removed=0
    while True:
        history,count=prepare(current)
        if count+tokens<=limit:return history,count,removed
        start=0
        while start<len(current)-1 and current[start]['role']=='system':start+=1
        if (start+1>=len(current)-1 or current[start]['role']!='user'
                or current[start+1]['role']!='assistant'):
            raise ValueError(f'Input {count} + output {tokens} exceeds {limit}-token Triad profile; use indexed planning')
        del current[start:start+2]
        removed+=1


def fit_native_output(messages, requested, limit, prepare):
    """Prefer the requested budget; for long requests fit actual residual room.
    Historical pairs may be dropped, never the current prompt/system instruction.
    The legacy short-request path remains strict; an exhausted window is an error.
    """
    if requested<=768:
        history,count,removed=fit_native(messages,requested,limit,prepare)
        return history,count,removed,requested
    current=[dict(m) for m in messages]
    removed=0
    while True:
        history,count=prepare(current)
        room=limit-count
        if room>=requested:return history,count,removed,requested
        # An open-ended request means use the available window, not discard
        # all useful conversational memory to chase an impossible budget.
        if requested>=limit and room>=min(1024,limit//4):
            return history,count,removed,min(requested,room)
        start=0
        while start<len(current)-1 and current[start]['role']=='system':start+=1
        if (start+1>=len(current)-1 or current[start]['role']!='user'
                or current[start+1]['role']!='assistant'):
            if room<1:raise ValueError('Active input fills native context; use indexed planning')
            return history,count,removed,min(requested,room)
        del current[start:start+2]
        removed+=1
