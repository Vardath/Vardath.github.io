"""Native sqlite-vec ranking of exact existing normalized local corpus vectors.

An isolated in-memory SQLite connection loads only the pinned package's
extension. No existing databases, SQL from callers, or model weights.
"""
import math
import sqlite3
from contextlib import closing
from importlib.metadata import version

TOL=2e-6

def checked_inputs(query,records):
    def vector(values):
        if (not isinstance(values,list) or not values
                or any(type(x) not in (float,int) or not math.isfinite(x) or abs(x)>1.000001 for x in values)
                or abs(math.fsum(x*x for x in values)-1)>1e-6):
            raise ValueError('Expected finite normalized vectors')
    vector(query)
    if not isinstance(records,list) or not records:raise ValueError('Expected vector records')
    seen=set()
    for row in records:
        if (not isinstance(row,dict) or set(row)!={'id','vector'}
                or not isinstance(row['id'],str) or not row['id'] or row['id'] in seen):
            raise ValueError('Invalid vector record')
        vector(row['vector'])
        if len(row['vector'])!=len(query):raise ValueError('Vector dimensions disagree')
        seen.add(row['id'])

def solve(query,records):
    checked_inputs(query,records)
    if version('sqlite-vec')!='0.1.9':raise RuntimeError('Unexpected vector search version')
    import sqlite_vec
    with closing(sqlite3.connect(':memory:')) as db:
        db.enable_load_extension(True)
        try:sqlite_vec.load(db)
        finally:db.enable_load_extension(False)
        native=db.execute('SELECT vec_version()').fetchone()[0]
        if native not in ('v0.1.9','0.1.9'):raise RuntimeError('Unexpected vector extension version')
        db.execute('CREATE TABLE vectors (id TEXT PRIMARY KEY, embedding BLOB NOT NULL)')
        db.executemany('INSERT INTO vectors VALUES (?,?)',
                       [(r['id'],sqlite_vec.serialize_float32(r['vector'])) for r in records])
        rows=db.execute('SELECT id,vec_distance_cosine(embedding,?) AS distance FROM vectors ORDER BY distance,id',
                        (sqlite_vec.serialize_float32(query),)).fetchall()
    return {'rows':[{'id':i,'distance':d} for i,d in rows]}

def verified_order(query,records,result):
    checked_inputs(query,records)
    if not isinstance(result,dict) or set(result)!={'rows'} or not isinstance(result['rows'],list):
        raise ValueError('Invalid vector search receipt')
    expected={r['id']:1-max(-1.,min(1.,math.fsum(a*b for a,b in zip(query,r['vector'])))) for r in records}
    seen=set();previous=-math.inf
    for row in result['rows']:
        if (not isinstance(row,dict) or set(row)!={'id','distance'} or not isinstance(row['id'],str)
                or row['id'] not in expected or row['id'] in seen
                or type(row['distance']) not in (int,float) or not math.isfinite(row['distance'])
                or row['distance']<previous or abs(row['distance']-expected[row['id']])>TOL):
            raise ValueError('Native vector search disagrees with independent cosine evidence')
        previous=row['distance'];seen.add(row['id'])
    if seen!=set(expected):raise ValueError('Vector search did not return the complete corpus')
    return [r['id'] for r in result['rows']]

def rank(query,records):
    from .intelligence_runtime import invoke
    checked_inputs(query,records)
    try:result=invoke('--vector-search',{'query':query,'records':records})
    except (ValueError,OSError,RuntimeError):
        return {'status':'unavailable','order':None}
    return {'status':'verified','order':verified_order(query,records,result)}
