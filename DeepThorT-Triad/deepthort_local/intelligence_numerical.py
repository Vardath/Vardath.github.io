"""Native numerical observations for the existing exact scientific calculator."""
import math
import sys
import warnings
from importlib.metadata import version
from .mathematics import number

# Advisory float64 sensitivity marker: kappa * machine epsilon reaches
# sqrt(epsilon), i.e. about half the nominal digits may be lost. This is
# not a measured error bound or a rejection of the exact rational system.
CONDITION_THRESHOLD=1/math.sqrt(sys.float_info.epsilon)

def solve(matrix,rhs):
    from packaging.specifiers import SpecifierSet
    expected='1.15.3' if sys.version_info[:2]==(3,10) else '1.17.1'
    supported='>=1.23.5,<2.5' if expected=='1.15.3' else '>=1.26.4,<2.7'
    if version('scipy')!=expected or version('numpy') not in SpecifierSet(supported):
        raise RuntimeError('Incompatible private numerical dependency')
    import numpy as np
    from scipy.linalg import solve as native_solve,LinAlgWarning
    from .scientific_computing import checked
    checked({'operation':'solve_linear_system','matrix':matrix,'rhs':rhs})
    # Existing exact typed inputs only. A floating observation is never
    # an authoritative solution, particularly near singularity.
    a=np.array([[float(number(v)) for v in row] for row in matrix],dtype=np.float64)
    b=np.array([float(number(v)) for v in rhs],dtype=np.float64)
    if not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError('Nonfinite numerical inputs')
    condition=float(np.linalg.cond(a,2))
    if not math.isfinite(condition) or condition>=CONDITION_THRESHOLD:
        return {'status':'ill_conditioned','condition_number_2':condition if math.isfinite(condition) else None}
    with warnings.catch_warnings():
        warnings.simplefilter('error',LinAlgWarning)
        try:values=native_solve(a,b,assume_a='gen',check_finite=True)
        except (LinAlgWarning,np.linalg.LinAlgError):
            return {'status':'numerical_solver_failed'}
    result=[float(v) for v in values]
    if not all(math.isfinite(v) for v in result):raise ValueError('Nonfinite numerical result')
    return {'values':result}

def compare(exact_values,receipt):
    if not isinstance(receipt,dict):return 'invalid_receipt'
    if receipt=={'status':'numerical_solver_failed'}:return 'numerical_solver_failed'
    if set(receipt)=={'status','condition_number_2'} and receipt['status']=='ill_conditioned':
        condition=receipt['condition_number_2']
        try:
            if condition is None or (type(condition) in (int,float) and math.isfinite(condition)
                                     and condition>=CONDITION_THRESHOLD):return 'ill_conditioned'
        except (OverflowError,TypeError,ValueError):pass
        return 'invalid_receipt'
    if set(receipt)!={'values'}:return 'invalid_receipt'
    values=receipt['values']
    if (not isinstance(values,list) or len(values)!=len(exact_values)
            or any(type(v) not in (int,float) for v in values)):
        return 'invalid_receipt'
    try:
        if not all(math.isfinite(v) for v in values):return 'invalid_receipt'
        exact=[float(number(v)) for v in exact_values]
        if not all(math.isfinite(v) for v in exact):return 'unavailable'
        # Absolute/relative tolerance is an observation criterion, not an
        # exact-error guarantee. Keep the canonical rational solution.
        return 'verified' if all(math.isclose(x,y,rel_tol=1e-9,abs_tol=1e-12)
                                 for x,y in zip(exact,values)) else 'disagreement'
    except (ValueError,OverflowError,TypeError):
        return 'unavailable'

def observe(matrix,rhs,exact_values):
    from .intelligence_runtime import invoke
    try:
        return compare(exact_values,invoke('--scientific-linear-check',{'matrix':matrix,'rhs':rhs},timeout=10))
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,OverflowError):
        return 'unavailable'
