"""Derive typed local workflow edges from owner-named source descriptors."""
import json
import re

from .formula_build import unique_mapping
from .graphic_card import prepare_card
from .project_bundle import parse_manifest, read_small
from .video import digest, local_file

OUTPUT=re.compile(r'(?i)\b(?:package|zip|bundle|save)\b[^.;\r\n]{0,50}?\bas\s+["\']?([a-z][a-z0-9_-]{0,39}\.zip)["\']?\s*[.!]?$')
FILES=re.compile(r'''(?ix)["']([a-z0-9][a-z0-9_. -]{0,100}\.(?:json|csv))["']
                     |(?<![\w./\\:-])([a-z0-9][a-z0-9_.-]{0,100}\.(?:json|csv))(?![\w/\\]|\.[\w.])''')
UNSAFE_SCOPE=re.compile(r'[/\\]|\b(?:do not|don.t|never|instead of|if .* then|only after)\b',re.I)
INTENTS={
    'report':r'\b(?:report|html table)\b', 'card':r'\b(?:(?:title|cover) card|landscape)\b',
    'video':r'\b(?:narrated video|video with narration)\b',
    'formula':r'\b(?:calculator|formula executable)\b',
    'workbook':r'\b(?:workbook|spreadsheet)\b',
    'vision':r'\b(?:inspect|review|analy[sz]e)\b.{0,45}\bimage\b',
}
SHAPES={
    frozenset(('palette','title','file')):'card',
    frozenset(('landscape','file')):'card',
    frozenset(('file','width','height','title','background','accent')):'card',
    frozenset(('script','narration','video','scenes')):'video',
    frozenset(('name','inputs','formula','examples')):'formula',
    frozenset(('image','question','report')):'vision',
    frozenset(('source','destination','total_column')):'workbook',
}


def from_owner_text(worker,directive,*,with_claims=False):
    directive=directive.strip()
    if len(directive)>4500 or UNSAFE_SCOPE.search(directive):
        raise ValueError('Name existing files in this project directly; remote paths, exceptions and conditional execution are not supported here')
    output=OUTPUT.search(directive.strip())
    if output is None:
        raise ValueError('Name a new local archive with “package as name.zip”')
    before=directive[:output.start()]
    names=list(dict.fromkeys(a or b for a,b in FILES.findall(before)))
    if not 1<=len(names)<=12:
        raise ValueError('Name one to twelve local input files explicitly')
    if len({x.casefold() for x in names})!=len(names):
        raise ValueError('Use only one spelling for each local source')
    evidence={}
    producers={}
    for name in names:
        src=local_file(worker.root,name,{'.csv','.json'})
        if src!=(worker.root/name):
            raise ValueError('Name the actual project file, not a link')
        if src.stat().st_size>8*1024*1024:
            raise ValueError(f'{name} exceeds the local workflow source limit')
        identity=digest(src)
        if src.suffix.casefold()=='.csv':
            kind,contents='report',{}
        else:
            contents=json.loads(read_small(src),object_pairs_hook=unique_mapping)
            kind=SHAPES.get(frozenset(contents)) if type(contents) is dict else None
        if kind is None or not re.search(INTENTS[kind],before,re.I):
            raise ValueError(f'No supported requested operation matched {name}')
        if kind=='card' and 'landscape' in contents and not re.search(r'\blandscape\b',before,re.I):
            raise ValueError(f'{name} is a landscape specification; ask for a landscape explicitly')
        evidence[name]=kind,identity,contents
        if kind=='card':
            spec,_,_=prepare_card(worker.store,worker.project,worker.chat,worker.root,name)
            output_image=spec['file']
            if output_image.casefold() in producers:
                raise ValueError(f'Two cards would create {output_image}')
            producers[output_image.casefold()]=(output_image,name)
    wanted={kind for kind,verb in INTENTS.items() if re.search(verb,before,re.I)}
    if wanted!={kind for kind,_,_ in evidence.values()}:
        raise ValueError('An output requested in chat does not have a supported input file')
    task_ids={name:f'step-{i}' for i,name in enumerate(evidence,1)}
    tasks=[]
    for name,(kind,identity,contents) in evidence.items():
        inputs=[]
        if kind=='video':
            scenes=contents['scenes']
            if not isinstance(scenes,list) or any(not isinstance(s,dict) or not isinstance(s.get('image'),str) for s in scenes):
                raise ValueError('A storyboard must identify its input images')
            inputs=[s['image'] for s in scenes]
        elif kind=='vision':
            image=contents['image']
            if not isinstance(image,str):
                raise ValueError('The image review does not name an image')
            inputs=[image]
        dependencies=[]
        for image in inputs:
            made=producers.get(image.casefold())
            if made is not None:
                if made[0]!=image:
                    raise ValueError('Use the same spelling for a generated image and its dependent input')
                dependencies.append(task_ids[made[1]])
        tasks.append({'id':task_ids[name],'kind':kind,'input':name,'after':sorted(set(dependencies))})
    raw=json.dumps({'bundle':output[1],'tasks':tasks},sort_keys=True).encode()
    _,validated=parse_manifest(raw)
    # Confirm the scope and sources through the same executable-worker checks;
    # keep this authorization fingerprint in the database before dispatching.
    actual=worker._prepare(validated,{},set())
    for name,(_,expected,_) in evidence.items():
        if digest(local_file(worker.root,name,{'.csv','.json'}))!=expected:
            raise ValueError(f'{name} changed while the request was checked')
    frozen={label:fields[2] for label,fields in actual.items()}
    if not with_claims:
        return raw,frozen
    claimed={output[1].casefold()}
    for _,_,_,_,names,_ in actual.values():
        paths={name.split('/')[0].casefold() for name in names}
        if collision:=claimed & paths:
            raise ValueError(f'The archive or a worker would write the same path: {min(collision)}')
        claimed.update(paths)
    return raw,frozen,claimed
