"""Offline candidate mean-shift segmentation, never a causal or anomaly verdict."""
import math
from importlib.metadata import version
from .mathematics import number

def parameters(spec):
    if not isinstance(spec,dict) or set(spec)!={'count','min_segment'}:
        raise ValueError('Expected requested count and minimum segment length')
    count,minimum=spec['count'],spec['min_segment']
    if type(count) is not int or count<1 or type(minimum) is not int or minimum<2:
        raise ValueError('Positive count and minimum segment of two or more rows required')
    return count,minimum

def checked_points(points,n,spec):
    count,minimum=parameters(spec)
    if (not isinstance(points,list) or len(points)>count
            or any(type(i) is not int for i in points) or points!=sorted(set(points))):
        raise ValueError('Invalid change-point sequence')
    ends=[0,*points,n]
    if any(b-a<minimum for a,b in zip(ends,ends[1:])):
        raise ValueError('Invalid segment boundaries')
    return points

def solve(values,spec):
    if version('ruptures')!='1.1.10':raise RuntimeError('Unexpected change-point library')
    import numpy as np
    from ruptures import Binseg
    from ruptures.exceptions import BadSegmentationParameters
    count,minimum=parameters(spec)
    if not isinstance(values,list) or not all(isinstance(v,str) for v in values):
        raise ValueError('Expected complete ordered exact numeric strings')
    if (count+1)*minimum>len(values):raise ValueError('Insufficient rows for requested segmentation')
    # Center and scale in exact arithmetic before float conversion; avoid
    # overflow and cancellation from unnecessarily large absolute offsets.
    exact=[number(v) for v in values]
    low,high=min(exact),max(exact)
    if low==high:return {'points':[]}
    signal=np.array([float((v-low)/(high-low)) for v in exact],dtype=np.float64)
    if not np.isfinite(signal).all():raise ValueError('Nonfinite signal')
    try:
        ends=Binseg(model='l2',min_size=minimum,jump=1).fit(signal).predict(n_bkps=count)
    except BadSegmentationParameters as exc:
        raise ValueError('Infeasible segmentation') from exc
    if not ends or ends[-1]!=len(values):raise ValueError('Missing terminal endpoint')
    points=[int(i) for i in ends[:-1]]
    return {'points':checked_points(points,len(values),spec)}

def observe(values,spec):
    count,minimum=parameters(spec)
    if any(v is None for v in values):
        return {'status':'missing_rows','points':[]}
    if (count+1)*minimum>len(values):
        return {'status':'insufficient_rows','points':[]}
    if min(values)==max(values):
        return {'status':'constant_signal','points':[]}
    from .intelligence_runtime import invoke
    try:
        receipt=invoke('--change-points',{'values':[str(v) for v in values],'spec':spec},timeout=30)
        if not isinstance(receipt,dict) or set(receipt)!={'points'}:raise ValueError('Invalid receipt')
        points=checked_points(receipt['points'],len(values),spec)
        # Breakpoint i is the number of preceding observations. CSV data
        # rows are one based, excluding the header.
        return {'status':'candidate_segmentation' if len(points)==count else 'partial_segmentation',
                'points':[{'after_data_row':i,'next_data_row':i+1} for i in points]}
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,OverflowError):
        return {'status':'unavailable','points':[]}
