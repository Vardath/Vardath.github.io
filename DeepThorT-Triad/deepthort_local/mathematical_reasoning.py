"""Exact symbolic linear reasoning on explicit numeric evidence, not model code."""
from importlib.metadata import version

def solve_linear(coefficients,constants):
    """Solve typed integer/rational coefficient data; never sympify arbitrary text."""
    import sympy as sp
    if version('sympy')!='1.14.0' or version('mpmath')!='1.3.0':
        raise RuntimeError('Unexpected symbolic math library version')
    if not isinstance(coefficients,list) or not 1<=len(coefficients)<=32:
        raise ValueError('Expected a nonempty coefficient matrix of at most 32 rows')
    if not isinstance(coefficients[0],list) or not 1<=len(coefficients[0])<=32:
        raise ValueError('Expected 1–32 variables')
    width=len(coefficients[0])
    if not isinstance(constants,list) or len(constants)!=len(coefficients):
        raise ValueError('One constant per equation is required')
    def number(value):
        if type(value) is int and abs(value)<=10**12:return sp.Integer(value)
        if (isinstance(value,list) and len(value)==2 and all(type(v) is int and abs(v)<=10**12 for v in value)
                and value[1]!=0):return sp.Rational(*value)
        raise ValueError('Use explicit integer or [numerator, denominator] values')
    if any(not isinstance(row,list) or len(row)!=width for row in coefficients):
        raise ValueError('Inconsistent matrix dimensions')
    a=sp.Matrix([[number(v) for v in row] for row in coefficients])
    b=sp.Matrix([number(v) for v in constants])
    variables=sp.symbols('x0:'+str(width))
    solutions=sp.linsolve((a,b),variables)
    if solutions==sp.EmptySet:return {'status':'inconsistent'}
    values=tuple(next(iter(solutions)))
    if any(v.free_symbols for v in values):return {'status':'underdetermined','rank':int(a.rank()),'variables':width}
    if a*sp.Matrix(values)!=b:raise RuntimeError('Exact substitution verification failed')
    return {'status':'unique','values':[str(v) for v in values],'verified_by_substitution':True}
