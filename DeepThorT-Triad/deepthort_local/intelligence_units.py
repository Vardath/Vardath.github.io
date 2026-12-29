"""Pint dimensional conversions checked against independent rational SI factors.

Typed, enumerated unit identifiers only. The host's exact rational result is
canonical; floating native calculations provide an independent check.
"""
from fractions import Fraction
from functools import lru_cache
from importlib.metadata import version
import math

# Dimension, SI multiplier, SI offset, native Pint spelling.
def entry(d,f,n,o='0'):
    return d,Fraction(f),Fraction(o),n
UNITS={
    'm':entry('length','1','meter'),'km':entry('length','1000','kilometer'),
    'cm':entry('length','1/100','centimeter'),'mm':entry('length','1/1000','millimeter'),
    'in':entry('length','0.0254','inch'),'ft':entry('length','0.3048','foot'),
    'mi':entry('length','1609.344','mile'),
    's':entry('time','1','second'),'min':entry('time','60','minute'),
    'h':entry('time','3600','hour'),'day':entry('time','86400','day'),
    'kg':entry('mass','1','kilogram'),'g':entry('mass','1/1000','gram'),
    'mg':entry('mass','1/1000000','milligram'),'lb':entry('mass','0.45359237','pound'),
    'm2':entry('area','1','meter**2'),'cm2':entry('area','1/10000','centimeter**2'),
    'ha':entry('area','10000','hectare'),
    'm3':entry('volume','1','meter**3'),'L':entry('volume','1/1000','liter'),
    'mL':entry('volume','1/1000000','milliliter'),
    'm/s':entry('speed','1','meter/second'),'km/h':entry('speed','5/18','kilometer/hour'),
    'mph':entry('speed','0.44704','mile/hour'),
    'Pa':entry('pressure','1','pascal'),'kPa':entry('pressure','1000','kilopascal'),
    'bar':entry('pressure','100000','bar'),'atm':entry('pressure','101325','standard_atmosphere'),
    'N':entry('force','1','newton'),'kN':entry('force','1000','kilonewton'),
    'J':entry('energy','1','joule'),'kJ':entry('energy','1000','kilojoule'),
    'Wh':entry('energy','3600','watt_hour'),'kWh':entry('energy','3600000','kilowatt_hour'),
    'W':entry('power','1','watt'),'kW':entry('power','1000','kilowatt'),
    'K':entry('temperature','1','kelvin'),'degC':entry('temperature','1','degC','273.15'),
    'degF':entry('temperature','5/9','degF','45967/180'),
    'delta_degC':entry('temperature_difference','1','delta_degC'),
    'delta_degF':entry('temperature_difference','5/9','delta_degF'),
}

def expected(value,source,target,uncertainty=None):
    from .mathematics import number
    if not isinstance(source,str) or not isinstance(target,str) or source not in UNITS or target not in UNITS:
        raise ValueError('Expected supported unit identifiers')
    magnitude=number(value)
    spread=number(uncertainty) if uncertainty is not None else None
    if spread is not None and spread<0:raise ValueError('Uncertainty must be nonnegative')
    a,b=UNITS[source],UNITS[target]
    if a[0]!=b[0]:return {'status':'incompatible_dimensions','source_dimension':a[0],'target_dimension':b[0]}
    result=(magnitude*a[1]+a[2]-b[2])/b[1]
    answer={'status':'converted','exact_value':str(result),'unit':target,'dimension':a[0]}
    if spread is not None:
        # For y=ax+b, absolute uncertainty scales by |a|, never by b.
        answer['exact_uncertainty']=str(spread*abs(a[1]/b[1]))
        answer['uncertainty_unit']={'degC':'delta_degC','degF':'delta_degF'}.get(target,target)
    return answer

@lru_cache(maxsize=1)
def _registry():
    from pint import UnitRegistry
    return UnitRegistry(cache_folder=None)

def solve(value,source,target,uncertainty=None):
    from .mathematics import number
    baseline=expected(value,source,target,uncertainty)
    pins={'Pint':'0.24.4','flexcache':'0.3','flexparser':'0.4','platformdirs':'4.4.0'}
    if any(version(k)!=v for k,v in pins.items()):raise RuntimeError('Unexpected unit library version')
    from pint import DimensionalityError
    registry=_registry()
    # Absolute temperatures and temperature differences are separate typed
    # quantities; a kelvin difference must not silently become an absolute.
    if {UNITS[source][0],UNITS[target][0]}=={'temperature','temperature_difference'}:
        return {'status':'incompatible_dimensions'}
    try:
        converted=registry.Quantity(float(number(value)),UNITS[source][3]).to(UNITS[target][3])
    except DimensionalityError:return {'status':'incompatible_dimensions'}
    magnitude=float(converted.magnitude)
    if not math.isfinite(magnitude):raise ValueError('Nonfinite conversion')
    result={'status':'converted','magnitude':magnitude}
    if uncertainty is not None:
        delta={'degC':'delta_degC','degF':'delta_degF','K':'kelvin'}
        src=delta.get(source,UNITS[source][3]);dst=delta.get(target,UNITS[target][3])
        spread=float(registry.Quantity(float(number(uncertainty)),src).to(dst).magnitude)
        if not math.isfinite(spread) or spread<0:raise ValueError('Invalid native uncertainty')
        result['uncertainty_magnitude']=spread
    return result

def verified(value,source,target,uncertainty=None):
    from .intelligence_runtime import invoke
    baseline=expected(value,source,target,uncertainty)
    payload={'value':value,'source':source,'target':target}
    if uncertainty is not None:payload['uncertainty']=uncertainty
    actual=invoke('--unit-conversion',payload)
    if baseline['status']=='incompatible_dimensions':
        if actual!={'status':'incompatible_dimensions'}:raise ValueError('Native dimensional result disagrees')
    else:
        magnitude=actual.get('magnitude')
        keys={'status','magnitude'}|({'uncertainty_magnitude'} if uncertainty is not None else set())
        if (set(actual)!=keys or actual['status']!='converted'
                or type(magnitude) not in (float,int) or not math.isfinite(magnitude)
                or not math.isclose(magnitude,float(Fraction(baseline['exact_value'])),rel_tol=2e-12,abs_tol=1e-9)):
            raise ValueError('Native unit conversion disagrees with independent rational calculation')
        if uncertainty is not None:
            spread=actual['uncertainty_magnitude']
            if (type(spread) not in (float,int) or not math.isfinite(spread) or spread<0
                    or not math.isclose(spread,float(Fraction(baseline['exact_uncertainty'])),rel_tol=2e-12,abs_tol=0.0)):
                raise ValueError('Native uncertainty disagrees with independent rational calculation')
    return dict(baseline,library='Pint',independent_rational_check=True,
                physical_feasibility_verified=False)
