"""Render a verified local PNG asset that another worker can consume."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Event, Thread
from contextlib import nullcontext

from .formula_build import unique_mapping
from .video import local_file
from .work_receipt import Submitted

REQUEST=re.compile(r'(?i)(?:please )?(?:make|create|render|design) (?:a )?(?:local )?(?:title|cover) card from '
                   r'["\']?([A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.json)["\']?[.!]?')
MEMORY_REQUEST=re.compile(r'(?i)(?:please )?(?:make|create|render|design) (?:a )?(?:title|cover) card '
                          r'(?:using|with) (?:my )?saved palette ([A-Za-z][A-Za-z0-9_-]{3,39}), '
                          r'titled ["\']?([A-Za-z0-9 _-]{1,100}?)["\']? as ([A-Za-z0-9_-]{1,53}\.png)[.!?]?')
PALETTE=re.compile(r'(?i)palette ([A-Za-z][A-Za-z0-9_-]{3,39}) uses background (#[0-9a-f]{6}) and accent (#[0-9a-f]{6})[.!]?')
LANDSCAPE_REQUEST=re.compile(r"(?is)(?:please )?(?:draw|illustrate|create) (?:a )?(?:local )?landscape "
                             r"[\"'](.{10,900})[\"'] as ([A-Za-z0-9_-]{1,53}\.png)[.!]?")
PALETTE_NAME=re.compile(r'[A-Za-z][A-Za-z0-9_-]{3,39}\Z')
OUTPUT=re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,52}\.png\Z',re.I)
COLOR=re.compile(r'#[0-9a-f]{6}\Z',re.I)
RESERVED={'con','prn','nul','aux',*(f'com{i}' for i in range(1,10)),*(f'lpt{i}' for i in range(1,10))}


def checked_card(spec):
    if type(spec) is not dict or set(spec)!={'file','width','height','title','background','accent'}:
        raise ValueError('A card needs file, width, height, title, background, and accent')
    file,width,height,title,base,accent=(spec[k] for k in ('file','width','height','title','background','accent'))
    if type(file) is not str or not OUTPUT.fullmatch(file) or file.split('.')[0].casefold() in RESERVED:
        raise ValueError('Choose a new local PNG name')
    if (type(width) is not int or type(height) is not int or not 320<=width<=3840 or not 180<=height<=2160):
        raise ValueError('Choose a cover card size between 320×180 and 3840×2160')
    if (type(title) is not str or not 1<=len(title)<=100 or not title.strip() or not title.isprintable()):
        raise ValueError('Choose a short single-line title')
    if (not all(type(x) is str and COLOR.fullmatch(x) for x in (base,accent)) or base.lower()==accent.lower()):
        raise ValueError('The background and accent must be different hexadecimal colours')
    return spec


def _read_card(root,name):
    source=local_file(root,name,{'.json'})
    with source.open('rb') as f:
        raw=f.read(8193)
    if len(raw)>8192:
        raise ValueError('The local cover card specification is larger than 8 KiB')
    return raw,json.loads(raw,object_pairs_hook=unique_mapping)


def read_card(root,name):
    return checked_card(_read_card(root,name)[1])


def landscape_spec(spec):
    if (type(spec) is not dict or set(spec)!={'file','landscape'} or type(spec['landscape']) is not str
            or not 10<=len(spec['landscape'].strip())<=900 or not spec['landscape'].isprintable()
            or type(spec['file']) is not str or not OUTPUT.fullmatch(spec['file'])
            or spec['file'].split('.')[0].casefold() in RESERVED):
        raise ValueError('A landscape needs a short description and a new local PNG name')
    from .local_landscape import WIDTH, HEIGHT
    return dict(spec,width=WIDTH,height=HEIGHT)


def prepare_card(store,project,chat,root,name):
    raw,spec=_read_card(root,name)
    memory=None
    if isinstance(spec,dict) and 'landscape' in spec:
        return landscape_spec(spec),None,sha256(raw).hexdigest()
    if isinstance(spec,dict) and 'palette' in spec:
        if (set(spec)!={'palette','title','file'} or type(spec['palette']) is not str
                or not PALETTE_NAME.fullmatch(spec['palette'])):
            raise ValueError('A saved-palette card needs palette, title, and file')
        spec,memory=from_palette(store,project,chat,spec['palette'],spec['title'],spec['file'])
    if memory is None:
        return checked_card(spec),None,sha256(raw).hexdigest()
    snapshot=json.dumps([spec,memory],sort_keys=True).encode()
    return spec,memory,sha256(sha256(raw).digest()+snapshot).hexdigest()


def from_palette(store, project, chat, palette, title, filename):
    candidates=[]
    for lane in ('active','long_term'):
        for row in store.recalled(project,chat,palette,lane=lane,maximum=24):
            match=PALETTE.fullmatch(row['body'].strip())
            if match and match[1].casefold()==palette.casefold():
                candidates.append((bool(row['useful']),row['id'],match[2].lower(),match[3].lower()))
    if not candidates:
        raise ValueError('No saved palette with that exact name was found in this conversation')
    best=max(candidates)
    if len({item[2:] for item in candidates if item[0]==best[0]})>1:
        raise ValueError('More than one set of colors matches; name a distinct palette or provide the colors')
    return checked_card(dict(file=filename,width=1280,height=720,title=title,
                             background=best[2],accent=best[3])),best[1]


def draw_card(spec,path):
    from PIL import Image,ImageDraw,ImageFont
    w,h=spec['width'],spec['height']
    base,accent=(tuple(bytes.fromhex(spec[key][1:])) for key in ('background','accent'))
    image=Image.new('RGB',(w,h),base)
    draw=ImageDraw.Draw(image)
    margin=max(16,w//10)
    border=max(2,h//180)
    draw.rectangle((margin//2,margin//2,w-margin//2-1,h-margin//2-1),outline=accent,width=border)
    draw.line((margin,int(.68*h),w-margin,int(.68*h)),fill=accent,width=border)
    center=(w//2,int(.47*h))
    font=None
    for size in range(min(w//11,h//5),11,-2):
        candidate=ImageFont.load_default(size=size)
        left,top,right,bottom=draw.textbbox(center,spec['title'],font=candidate,anchor='mm')
        if left>=margin and right<=w-margin and top>=margin and bottom<=int(.64*h):
            font=candidate
            break
    if font is None:
        raise ValueError('The title does not fit inside the selected dimensions')
    contrast=(248,249,255) if sum(x*y for x,y in zip(base,(.21,.72,.07)))<125 else (20,22,32)
    draw.text(center,spec['title'],font=font,fill=contrast,anchor='mm')
    colors=image.crop((left,top,right,bottom)).getcolors(maxcolors=4096) or []
    if not any(color[1]==contrast for color in colors):
        raise ValueError('The card did not produce readable title pixels')
    image.save(path,format='PNG')
    with Image.open(path) as observed:
        observed.load()
        if (observed.format!='PNG' or observed.size!=(w,h) or observed.getpixel((0,0))!=base or
                observed.getpixel((w//2,int(.68*h)))!=accent):
            raise ValueError('The reopened PNG did not match its declared size or colours')


class CardWorker:
    def __init__(self,store,project,chat,root,checkpoint=None,admission=None):
        self.store,self.project,self.chat,self.root=store,project,chat,Path(root).resolve(strict=True)
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-card')
        self.checkpoint,self.admission=checkpoint,admission

    def enqueue(self,request,*,bundle_parent=None,expected_source=None):
        match=REQUEST.fullmatch(request.strip())
        saved=MEMORY_REQUEST.fullmatch(request.strip())
        landscape=LANDSCAPE_REQUEST.fullmatch(request.strip())
        if match is None and saved is None and landscape is None:
            return None
        memory=None
        try:
            if landscape:
                spec=landscape_spec({'landscape':landscape[1],'file':landscape[2]})
            elif saved:
                spec,memory=from_palette(self.store,self.project,self.chat,*saved.groups())
            else:
                spec,memory,identity=prepare_card(self.store,self.project,self.chat,self.root,match[1])
                if expected_source is not None and identity!=expected_source:
                    raise ValueError('The card specification or saved palette changed after review')
            manual=None
            if 'landscape' in spec:
                from .local_landscape import constraints,owner_scene
                constraints(spec['landscape'])
                manual=owner_scene(spec['landscape'])
                if manual is None and (self.checkpoint is None or not Path(self.checkpoint).is_dir()):
                    raise ValueError('Set up the optional local illustration model for free-form landscapes, '
                                     'or give an explicit design: sky #112244, ground #225533, sun #ffb822')
            if (self.root/spec['file']).exists() or (self.root/spec['file']).is_symlink():
                raise ValueError('The target PNG already exists; it was not overwritten')
        except (OSError,ValueError,UnicodeError) as error:
            return f'I did not queue a card: {error}.'
        token=self.store.register_work(self.project,self.chat,request,1,bundle_parent=bundle_parent)
        self.pool.submit(self.build,token,spec,memory,manual)
        note=f' using saved palette memory #{memory}' if memory is not None else ''
        task=('landscape from your explicit design' if manual is not None else 'landscape with the local model') if 'landscape' in spec else 'card'+note
        return Submitted(f'Job #{token} will render and verify the local PNG {task}.',token,
                         recalled_memories=(memory,) if memory is not None else ())

    def build(self,token,spec,memory=None,manual=None):
        lease=self.store.claim_work(token)
        if not lease:
            return
        saved=0
        done=Event()
        pulse=None
        if 'landscape' in spec:
            def renew():
                while not done.wait(20):
                    if not self.store.heartbeat(token,lease):
                        return
            pulse=Thread(target=renew,daemon=True)
            pulse.start()
        try:
            with TemporaryDirectory(prefix='.card-',dir=self.root) as part:
                stage=Path(part)/spec['file']
                if manual is not None:
                    from .local_landscape import render_scene
                    render_scene(manual,stage)
                elif 'landscape' in spec:
                    from .local_landscape import illustrate
                    def revision(reason):
                        self.store.progress(token,'running','running','Local model revising illustration: '+reason,0,lease=lease)
                    self.store.progress(token,'running','running','Composing a local illustration.',0,lease=lease)
                    with self.admission if self.admission is not None else nullcontext():
                        if not self.store.heartbeat(token,lease):
                            return
                        illustrate(self.checkpoint,spec['landscape'],stage,on_revision=revision,
                                   active=lambda:self.store.heartbeat(token,lease))
                else:
                    draw_card(spec,stage)
                identity=sha256(stage.read_bytes()).digest()
                if not self.store.heartbeat(token,lease):
                    return
                final=self.root/spec['file']
                if not self.store.publish_work(token,lease,lambda:os.link(stage,final)):
                    return
                if sha256(final.read_bytes()).digest()!=identity:
                    raise ValueError('Reopened PNG bytes did not match the verified card')
                saved=1
            progress=f"Rendered and reopened {spec['file']} ({spec['width']} × {spec['height']}). Nothing was uploaded."
            self.store.progress(token,'running','waiting_verification',progress,saved,lease=lease)
            evidence=(memory,spec['file'],identity.hex()) if memory is not None else None
            self.store.progress(token,'waiting_verification','complete',progress,saved,memory_use=evidence)
        except Exception as error:
            try:
                self.store.progress(token,'running','failed',str(error)[:240],saved,lease=lease)
            except RuntimeError:
                pass

        finally:
            done.set()
            if pulse is not None:
                pulse.join(1)

    def close(self):
        self.pool.shutdown(wait=False)
