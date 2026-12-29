"""Check that all native scenario receipts refer to the exact same deliverable.

The evidence directory must be populated by trusted runners, not the app's
models or a generated checklist. This verifies consistency, not authorship.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

SCENARIOS=tuple('ABCDEFGHIJKLMNO')
DIGEST=re.compile(r'[0-9a-f]{64}\Z')
COMMIT=re.compile(r'[0-9a-f]{40}\Z')


def file_sha(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError('Installer must be an ordinary verified file')
    h=sha256()
    with path.open('rb') as f:
        while data:=f.read(1024*1024):
            h.update(data)
    return h.hexdigest()


def keys_once(pairs):
    values={}
    for k,v in pairs:
        if k in values:
            raise ValueError('Duplicate receipt key')
        values[k]=v
    return values


def assess(installer,brief_sha,source_commit,evidence):
    if not DIGEST.fullmatch(brief_sha) or not COMMIT.fullmatch(source_commit):
        raise ValueError('Use the exact commissioned brief hash and source commit')
    digest=file_sha(installer)
    statuses={}
    evidence=evidence.resolve(strict=True)
    for scenario in SCENARIOS:
        file=evidence/(scenario+'.json')
        if not file.is_file() or file.is_symlink():
            statuses[scenario]='missing native scenario receipt'
            continue
        if file.stat().st_size>256*1024:
            statuses[scenario]='oversized scenario receipt'
            continue
        try:
            r=json.loads(file.read_bytes(),object_pairs_hook=keys_once)
            if (type(r) is not dict or r.get('scenario')!=scenario or r.get('system')!='windows-native'
                    or r.get('actor')!='trusted_scenario_harness' or r.get('success') is not True):
                raise ValueError('no successful native proof')
            if (r.get('installer_sha256'),r.get('source_commit'),r.get('brief_sha256'))!=(digest,source_commit,brief_sha):
                raise ValueError('receipt belongs to different installer, source, or brief')
            observations=r.get('observations')
            if not isinstance(observations,list) or not observations or not all(type(x) is str and x.strip() for x in observations):
                raise ValueError('no observed execution results')
        except (ValueError,OSError) as error:
            statuses[scenario]=str(error)
        else:
            statuses[scenario]='verified'
    return {'full_commissioning_ready':all(v=='verified' for v in statuses.values()),
            'installer_sha256':digest,'brief_sha256':brief_sha,'source_commit':source_commit,
            'verified_count':sum(v=='verified' for v in statuses.values()),'required_count':len(SCENARIOS),
            'scenario_status':statuses}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--installer',type=Path,required=True)
    p.add_argument('--brief-sha256',required=True)
    p.add_argument('--source-commit',required=True)
    p.add_argument('--evidence',type=Path,required=True)
    a=p.parse_args()
    result=assess(a.installer,a.brief_sha256,a.source_commit,a.evidence)
    print(json.dumps(result,indent=2))
    return 0 if result['full_commissioning_ready'] else 1


if __name__=='__main__':
    raise SystemExit(main())
