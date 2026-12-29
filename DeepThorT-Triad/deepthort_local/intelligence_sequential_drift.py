"""Sequential drift observations over explicitly normalized outcome streams."""
from importlib.metadata import version
from .mathematics import number

def parameters(spec):
    if not isinstance(spec,dict) or set(spec)!={'delta'} or not isinstance(spec['delta'],str):
        raise ValueError('Expected explicit rational ADWIN delta')
    delta=number(spec['delta'])
    if not 0<delta<1 or not 0<float(delta)<1:
        raise ValueError('Delta must be strictly between zero and one')
    return float(delta)

def checked(receipt,n):
    if not isinstance(receipt,dict) or set(receipt)!={'signals'}:
        raise ValueError('Invalid drift receipt')
    signals=receipt['signals']
    if (not isinstance(signals,list) or any(type(i) is not int or not 1<=i<=n for i in signals)
            or signals!=sorted(set(signals))):
        raise ValueError('Invalid drift observation row')
    return signals

def solve(values,spec):
    from packaging.specifiers import SpecifierSet
    if version('river')!='0.22.0' or any(version(k) not in SpecifierSet(bounds) for k,bounds in (
            ('numpy','>=1.23.0'),('scipy','>=1.14.1,<2'),('pandas','>=2.2.3,<3'))):
        raise RuntimeError('Incompatible sequential learning dependencies')
    from river.drift import ADWIN
    delta=parameters(spec)
    if not isinstance(values,list) or not all(isinstance(v,str) for v in values):
        raise ValueError('Expected normalized outcome strings')
    detector=ADWIN(delta=delta,clock=1)
    signals=[]
    for i,value in enumerate(values,1):
        exact=number(value)
        if not 0<=exact<=1:raise ValueError('Expected normalized outcome in [0,1]')
        detector.update(float(exact))
        if detector.drift_detected:signals.append(i)
    return {'signals':signals}

def observe(values,spec):
    parameters(spec)
    if any(v is None for v in values):return {'status':'missing_rows','signals':[]}
    if any(not 0<=v<=1 for v in values):return {'status':'normalization_required','signals':[]}
    from .intelligence_runtime import invoke
    try:
        rows=checked(invoke('--sequential-drift',{'values':[str(v) for v in values],'spec':spec},timeout=30),len(values))
        return {'status':'candidate_drift' if rows else 'no_signal_observed',
                'signals':[{'detected_at_data_row':i} for i in rows]}
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,OverflowError):
        return {'status':'unavailable','signals':[]}
