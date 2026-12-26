"""Verify the original native plan, decoded PCM, scores and exact retained prefix."""
from __future__ import annotations
import hashlib
import re
from pathlib import Path
import wave
from .source_binding import canonical,digest,hash_file,json_file,safe,verify_completed_receipt


def approved(root,scope,name):
    row,checksum=json_file(Path(root)/(name+'.json'))
    identity=row.get('identity',{})
    plan=row.get('candidate')
    if (identity.get('scope')!=scope or identity.get('name')!=name or
        not isinstance(identity.get('prompt_sha256'),str) or not re.fullmatch(r'[0-9a-f]{64}',identity['prompt_sha256']) or
        row.get('candidate_sha256')!=digest(canonical(plan).encode('utf8')) or
        not isinstance(row.get('review'),dict) or row['review'].get('accepted') is not True):
        raise ValueError('Original native approval is missing or changed: '+name)
    return plan,checksum


def verify_pcm_prefix(original, extended, expected_original, expected_extended):
    """Compare actual decoded frames; no writes or re-encoding of originals."""
    safe(original);safe(extended)
    if expected_extended<expected_original:raise ValueError('New audio shorter than source')
    hashed=hashlib.sha256()
    with wave.open(str(original),'rb') as a,wave.open(str(extended),'rb') as b:
        spec=lambda f:(f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getcomptype())
        if spec(a)!=spec(b) or a.getnframes()!=expected_original or b.getnframes()!=expected_extended:
            raise ValueError('New version changed source audio profile or length')
        left=expected_original
        while left:
            n=min(left,8192);x=a.readframes(n);y=b.readframes(n)
            if len(x)!=n*a.getsampwidth()*a.getnchannels() or x!=y:raise ValueError('Original decoded audio prefix changed')
            hashed.update(x);left-=n
    return hashed.hexdigest()


def verify_original(root, scope, source, *, composer, audit_builder, verified_cells=None):
    """Use the exact product's existing musical arrangement and PCM auditors.

    At initial registration the returned evidence is bound to the trusted job.
    Later source resolution must compare the full returned object to that record.
    No historical approval is represented as a new extension approval.
    """
    root=Path(root);evidence=verify_completed_receipt(root,scope,source,sample_rate=composer.RATE)
    saved_tempo,ts=approved(root,scope,'Music tempo selection')
    tempo=saved_tempo['bpm'];rows=composer.grid(source.seconds,tempo)
    approvals={'Music tempo selection':ts}
    if (root/'Music song structure.json').exists():
        plan,h=approved(root,scope,'Music song structure');approvals['Music song structure']=h
        composer.check_plan(plan,rows)
    else:
        instruments,h=approved(root,scope,'Music instrumentation');approvals['Music instrumentation']=h
        arrangement,h=approved(root,scope,'Music allocated arrangement');approvals['Music allocated arrangement']=h
        plan=composer.allocate_sections(instruments,arrangement,rows)
    if plan['title']!=source.title or len(rows)!=len(evidence['phrases']):raise ValueError('Original source plan identity differs')
    names=list(sorted(evidence['audio']));receipts=[]
    prior=theme=None;used=set();cells=[]
    # Names sort mix before stems; validate each exact rendered score and stem.
    for row in rows:
        folder=root/f"phrase-{row['index']:04d}";r,_=json_file(folder/'receipt.json')
        if r['grid']!=row:raise ValueError('Original exact beat grid differs')
        midi=(folder/'section.mid').read_bytes();actual=composer.arrangement.inspect(midi)
        if actual.get('bpm')!=tempo or [(p['name'],p['program']) for p in actual['parts']]!=[(p['name'],p['program']) for p in plan['parts']]:raise ValueError('Original tempo or instrument identity differs')
        idx=row['index'];prefix=f'Music phrase {idx} '
        available=[prefix+n for n in ('composition','variation','selection') if (root/(prefix+n+'.json')).exists()]
        if len(available)!=1:raise ValueError('Original phrase must have exactly one native approval')
        name=available[0];candidate,h=approved(root,scope,name);approvals[name]=h
        if name.endswith('composition'):
            value=candidate
        else:
            if prior is None:
                seed,h=json_file(root/'Music opening seed source.json')
                if seed.get('scope')!=scope or seed.get('candidate_sha256')!=digest(canonical(seed.get('candidate')).encode('utf8')) or seed.get('approved_score') is not False:
                    raise ValueError('Original opening seed is not bound to the source')
                approvals['Music opening seed source']=h
                options=composer.seed_variations(seed['candidate'],plan,tempo,row,used)
            else:
                options=composer.variation_candidates(prior,theme,plan,tempo,row,used)
            chosen=[x['score'] for x in options if x['id']==candidate.get('choice')]
            if len(chosen)!=1:raise ValueError('Original musical selection differs from offered musical scores')
            value=chosen[0]
        raw,spec,score_sha=composer.score_from_cells(value,plan,tempo,row)
        if score_sha in used:raise ValueError('Original score repeated')
        used.add(score_sha);prior=value
        if theme is None:theme=value
        if raw!=midi or score_sha!=r['score_sha256']:raise ValueError('Original MIDI round trip differs')
        if 'vocal_score_sha256' in r:
            vocal,_=json_file(folder/'vocal-score.json');spec={'instrument_spec':spec,'vocal_score':vocal}
            lyric,h=approved(root,scope,prefix+'lyrics');approvals[prefix+'lyrics']=h
            if lyric.get('line')!=vocal.get('line') or not lyric.get('melody') or any(
                n.get('pitch')!=composer.PITCH_NAMES[lyric['melody'][i%len(lyric['melody'])]] for i,n in enumerate(vocal.get('notes',()))):
                raise ValueError('Original approved vocal melody or lyrics differs')
        if digest(canonical(spec).encode('utf8'))!=r['render_spec_sha256']:raise ValueError('Original render specification differs')
        audio={n:composer.inspect_wave(folder/n,row['frames'],require_signal=n=='mix.wav') for n in names}
        if audio!=r['audio'] or composer.verify_stem_sum(folder,names,row['frames'])!=r['max_stem_mix_error']:raise ValueError('Original decoded phrase audio differs')
        receipts.append(r);cells.append(value)
    complete=root/'complete';report,_=json_file(complete/'receipt.json')
    if {n:composer.inspect_wave(complete/n,evidence['frames'],require_signal=n=='mix.wav') for n in names}!=report['audio']:
        raise ValueError('Original completed PCM differs')
    # Verify complete stems are exactly the ordered phrase PCM, not another
    # same-duration recording with metadata engineered to match.
    for n in names:
        with wave.open(str(complete/n),'rb') as assembled:
            for row in rows:
                with wave.open(str(root/f"phrase-{row['index']:04d}"/n),'rb') as part:
                    left=row['frames']
                    while left:
                        take=min(8192,left);x=part.readframes(take)
                        if not x or x!=assembled.readframes(take):raise ValueError('Original PCM not the actual phrase assembly')
                        left-=take
            if assembled.readframes(1):raise ValueError('Extra original PCM')
    audit,audit_sha=json_file(complete/'music-structure-audit.json')
    if audit_builder(root,plan,rows,receipts)!=audit:raise ValueError('Original structural audit differs')
    evidence.update(semantic_musical_audit_verified=True,approval_hashes=approvals,
        plan_sha256=digest(canonical(plan).encode('utf8')),structure_audit_sha256=audit_sha,tempo=tempo,
        aesthetic_or_listening_quality_verified=False)
    if verified_cells is not None:verified_cells.extend(cells)
    return evidence,plan,rows,receipts
