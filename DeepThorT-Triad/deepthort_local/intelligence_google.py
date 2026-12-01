"""Local bundled Google discovery; only builds requests, never sends them."""
from importlib.metadata import version
from urllib.parse import urlsplit,parse_qs,urlencode

VERSION='2.202.0'

def parameters(spec):
    from .drive_storage import ID,FIELDS
    if (not isinstance(spec,dict) or set(spec)!={'folder_id','limit'}
            or not isinstance(spec['folder_id'],str) or not ID.fullmatch(spec['folder_id'])
            or type(spec['limit']) is not int or not 1<=spec['limit']<=20):
        raise ValueError('Invalid typed Drive list plan')
    return {'q':"'"+spec['folder_id']+"' in parents and trashed = false",
            'pageSize':spec['limit'],'fields':'nextPageToken,files('+FIELDS+')',
            'supportsAllDrives':True,'includeItemsFromAllDrives':True}

def expected_query(spec):
    return {k:['true' if v is True else str(v)] for k,v in parameters(spec).items()}

def checked(spec,receipt):
    from .drive_storage import HOST,BASE
    if (not isinstance(receipt,dict) or set(receipt)!={'method','uri'} or
            receipt['method']!='GET' or not isinstance(receipt['uri'],str)):
        raise ValueError('Expected read-only Google discovery receipt')
    u=urlsplit(receipt['uri'])
    if u.scheme!='https' or u.netloc!=HOST or u.path!=BASE+'/files' or u.fragment:
        raise ValueError('Unexpected Drive endpoint')
    query=parse_qs(u.query,keep_blank_values=True,strict_parsing=True)
    if 'alt' in query:
        if query.pop('alt')!=['json']:raise ValueError('Unexpected Google representation')
    if query!=expected_query(spec):raise ValueError('Google request differs from reviewed scope')
    return '/files?'+u.query

class OfflineTransport:
    def request(self,*args,**kwargs):
        raise AssertionError('Static discovery must never use a network transport')

def solve(spec):
    params=parameters(spec)
    if version('google-api-python-client')!=VERSION:raise RuntimeError('Unexpected Google client version')
    from googleapiclient.discovery import build
    service=build('drive','v3',http=OfflineTransport(),static_discovery=True,cache_discovery=False)
    request=service.files().list(**params)
    if request.body is not None:raise ValueError('Unexpected body on Drive read')
    receipt={'method':request.method,'uri':request.uri}
    checked(spec,receipt)
    return receipt

def listing_path(spec,*,root=None):
    """Use verified SDK when ready, preserve the original reviewed fallback."""
    from .intelligence_plugins import installed
    from .intelligence_runtime import invoke
    from .triad_profiles import ROOT
    root=ROOT if root is None else root
    fallback='/files?'+urlencode({k:v[0] for k,v in expected_query(spec).items()})
    if not installed(root):return fallback,'reviewed_reference'
    try:
        return checked(spec,invoke('--google-drive-list-plan',spec,root=root)),'google_discovery_verified'
    except ValueError:
        return fallback,'reviewed_reference_sdk_unavailable'
