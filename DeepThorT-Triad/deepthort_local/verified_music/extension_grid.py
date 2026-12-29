"""Additional timeline only; never regrid or edit the retained source phrases."""
from __future__ import annotations
import math

def additional_rows(original_rows, original_seconds, target_seconds, bpm, *, rate, ppq, max_segment_seconds, max_ticks):
    if any(type(v) is not int or v<=0 for v in (original_seconds,target_seconds,bpm,rate,ppq,max_segment_seconds,max_ticks)) or target_seconds<=original_seconds:
        raise ValueError('Invalid extension timeline')
    if rate*60%bpm or 60_000_000%bpm or ppq*bpm%60:
        raise ValueError('Original tempo cannot use exact extension sample grid')
    frames_per_beat=rate*60//bpm;ticks_per_second=ppq*bpm//60
    cursor=0
    for i,r in enumerate(original_rows,1):
        if r.get('index')!=i or r.get('start_frame')!=cursor or type(r.get('frames')) is not int or r['frames']<=0:
            raise ValueError('Original timeline is not contiguous')
        if type(r.get('ticks')) is not int or r['ticks']<=0 or r['ticks']*frames_per_beat!=r['frames']*ppq:
            raise ValueError('Original sample/tick timeline differs')
        cursor+=r['frames']
    if cursor!=original_seconds*rate:raise ValueError('Original duration differs')
    # Whole bar interiors when possible; exact rational final partial beat.
    cap=min(max_ticks//ppq*ppq,max_segment_seconds*bpm//60*ppq)
    if cap<ppq:raise ValueError('Extension segment capacity too small')
    chunk=max(ppq,cap//(4*ppq)*(4*ppq))
    remaining=(target_seconds-original_seconds)*ticks_per_second
    rows=[]
    while remaining:
        ticks=remaining if remaining<=cap else chunk
        # Exact integer sample count for each row, including final fraction.
        frames_numerator=ticks*frames_per_beat
        if frames_numerator%ppq:raise ValueError('Extension boundary cannot be represented exactly')
        frames=frames_numerator//ppq
        if frames>rate*max_segment_seconds or ticks>max_ticks:raise ValueError('Extension phrase exceeds bounded renderer')
        rows.append({'index':len(original_rows)+len(rows)+1,'ticks':ticks,'beats':math.ceil(ticks/ppq),'start_frame':cursor,'frames':frames})
        cursor+=frames;remaining-=ticks
    if cursor!=target_seconds*rate:raise ValueError('Extension duration is not exact')
    return rows
