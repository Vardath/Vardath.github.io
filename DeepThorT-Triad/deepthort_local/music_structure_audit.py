"""Read-only diagnostic of the actual scored musical form, not an aesthetic verdict."""
from __future__ import annotations
import hashlib,json
from collections import Counter
from pathlib import Path
from . import musical_arrangement as arrangement
from .source_security import linked

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def score_shapes(score):
    """Distinguish genuine contour/rhythm change from transposition or volume."""
    contour=[];rhythm=[];absolute=[]
    for part in score['parts']:
        notes=sorted(part['notes'],key=lambda n:(n[0],n[2],n[1],n[3]))
        if not notes:raise ValueError('Empty authored musical part')
        first=notes[0][2]
        contour.append([part['name'],[[n[0],n[1],n[2]-first] for n in notes]])
        rhythm.append([part['name'],[[n[0],n[1]] for n in notes]])
        absolute.append([part['name'],[[n[0],n[1],n[2]] for n in notes]])
    return dict(transposition_invariant=digest(contour),rhythm=digest(rhythm),absolute=digest(absolute))

def build_audit(base,plan,rows,receipts):
    base=Path(base)
    if len(rows)!=len(receipts) or len(rows)!=sum(x['segments'] for x in plan['sections']):
        raise ValueError('Incomplete actual scored form')
    sections=[];all_phrases=[];previous=None
    cursor=0;all_counts=Counter()
    for section in plan['sections']:
        phrases=[];transition=None
        for ignored in range(section['segments']):
            row,receipt=rows[cursor],receipts[cursor];cursor+=1
            if row!=receipt['grid']:raise ValueError('Actual score grid mismatch')
            source=base/f"phrase-{row['index']:04d}"/'section.mid'
            if linked(source) or not source.is_file():raise ValueError('Missing original phrase score')
            with source.open('rb') as f:raw=f.read(arrangement.MAX_BYTES+1)
            if len(raw)>arrangement.MAX_BYTES:raise ValueError('Actual phrase score exceeds arrangement bound')
            if hashlib.sha256(raw).hexdigest()!=receipt['midi_sha256']:raise ValueError('Actual score changed')
            score=arrangement.inspect(raw);shape=score_shapes(score)
            if [p['name'] for p in score['parts']]!=[p['name'] for p in plan['parts']]:
                raise ValueError('Actual instrument identities differed')
            if previous is not None:
                transitions=[]
                for a,b in zip(previous['parts'],score['parts']):
                    final=max(a['notes'],key=lambda n:(n[0]+n[1],n[0],n[2]))
                    first=min(b['notes'],key=lambda n:(n[0],n[2]))
                    transitions.append({'part':b['name'],'semitones':first[2]-final[2]})
                if not phrases:
                    transition={'prior_phrase':row['index']-1,'new_phrase':row['index'],'pitch_jumps':transitions}
            section_phrase=dict(index=row['index'],midi_sha256=receipt['midi_sha256'],**shape)
            phrases.append(section_phrase);all_phrases.append(section_phrase);previous=score
            all_counts[shape['transposition_invariant']]+=1
        sections.append({'name':section['name'],'planned_development':section['development'],'phrases':phrases,
            'distinct_relative_shapes':len({p['transposition_invariant'] for p in phrases}),
            'distinct_rhythm_shapes':len({p['rhythm'] for p in phrases}),'entry_transition':transition})
    adjacent_equal=sum(a['transposition_invariant']==b['transposition_invariant'] for a,b in zip(all_phrases,all_phrases[1:]))
    n=len(all_phrases);rhythms=len({p['rhythm'] for p in all_phrases})
    repeated=sum(count-1 for count in all_counts.values())
    warnings=[]
    if n>1 and repeated==n-1:
        warnings.append('All phrases share the same pitch-interval and timing shape, even if absolute pitches or volume differ.')
    if n>=4 and rhythms==1:
        warnings.append('All phrases use the same onset/duration shape; intended rhythmic contrast warrants listening review.')
    if n>=4 and adjacent_equal>=max(2,(n-1)//2+1):
        warnings.append('Repeated adjacent relative shapes exceed half of the phrase transitions; check development rather than a transposed loop.')
    return {'schema':'cobble-actual-score-structure-v1','phrase_count':n,'distinct_absolute_pitch_timing_shapes':len({p['absolute'] for p in all_phrases}),
        'distinct_relative_pitch_timing_shapes':len(all_counts),'distinct_rhythm_shapes':rhythms,
        'repeated_relative_shape_count':repeated,'adjacent_same_relative_shape_count':adjacent_equal,
        'sections':sections,'warnings':warnings,'aesthetic_or_listening_quality_verified':False,
        'whole_release_verified':False}
