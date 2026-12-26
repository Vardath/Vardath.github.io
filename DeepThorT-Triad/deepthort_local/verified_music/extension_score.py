"""Validate the actual authored cells at the added exact sample boundary."""
from __future__ import annotations
from copy import deepcopy


def score_for_added_phrase(candidate,plan,bpm,row,*,composer):
    """Use the original scoring engine; a fractional final beat stays musical.

    The independent reviewer must see the exact resulting (possibly clipped)
    MIDI notes before any rendering. No existing recording is stretched.
    """
    ppq=composer.PPQ;full_ticks=row['beats']*ppq
    if row['ticks']==full_ticks:return composer.score_from_cells(candidate,plan,bpm,row)
    if not full_ticks-ppq<row['ticks']<full_ticks:raise ValueError('Invalid partial-beat extension')
    frames_per_beat=composer.RATE*60//bpm
    whole=dict(row,ticks=full_ticks,frames=row['beats']*frames_per_beat)
    raw,_,_=composer.score_from_cells(candidate,plan,bpm,whole)
    complete=composer.arrangement.inspect(raw)
    parts=[]
    for part in complete['parts']:
        notes=[]
        for start,length,pitch,velocity in part['notes']:
            if start>=row['ticks']:continue
            notes.append([start,min(length,row['ticks']-start),pitch,velocity])
        if not notes:raise ValueError('Every stable instrumental part needs actual notes in the new phrase')
        parts.append({'name':part['name'],'notes':notes})
    # On a short final cut falling inside a rhythmic rest, use the authored
    # final note as a held ending. The reviewer receives this actual score.
    all_notes=[n for p in parts for n in p['notes']]
    final=max(all_notes,key=lambda n:(n[0]+n[1],n[0]))
    final[1]=row['ticks']-final[0]
    return composer.checked_score({'parts':parts},plan,bpm,row)
