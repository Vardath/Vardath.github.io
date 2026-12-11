"""Render a verified local PNG asset that another worker can consume."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .formula_build import unique_mapping
from .video import local_file
from .work_receipt import Submitted

REQUEST=re.compile(r'(?i)(?:please )?(?:make|create|render|design) (?:a )?(?:local )?(?:title|cover) card from '
                   r'["\']?([A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.json)["\']?[.!]?')
OUTPUT=re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,52}\.png\Z',re.I)
COLOR=re.compile(r'#[0-9a-f]{6}\Z',re.I)
RESERVED={'con','prn','nul','aux',*(f'com{i}' for i in range(1,10)),*(f'lpt{i}' for i in range(1,10))}


def read_card(root,name):
    source=local_file(root,name,{'.json'})
    with source.open('rb') as f:
        raw=f.read(8193)
    if len(raw)>8192:
        raise ValueError('The local cover card specification is larger than 8 KiB')
    spec=json.loads(raw,object_pairs_hook=unique_mapping)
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
    def __init__(self,store,project,chat,root):
        self.store,self.project,self.chat,self.root=store,project,chat,Path(root).resolve(strict=True)
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-card')

    def enqueue(self,request,*,bundle_parent=None):
        match=REQUEST.fullmatch(request.strip())
        if match is None:
            return None
        try:
            spec=read_card(self.root,match[1])
            if (self.root/spec['file']).exists() or (self.root/spec['file']).is_symlink():
                raise ValueError('The target PNG already exists; it was not overwritten')
        except (OSError,ValueError,UnicodeError) as error:
            return f'I did not queue a card: {error}.'
        token=self.store.register_work(self.project,self.chat,request,1,bundle_parent=bundle_parent)
        self.pool.submit(self.build,token,spec)
        return Submitted(f'Job #{token} will render and verify the local PNG card.',token)

    def build(self,token,spec):
        lease=self.store.claim_work(token)
        if not lease:
            return
        saved=0
        try:
            with TemporaryDirectory(prefix='.card-',dir=self.root) as part:
                stage=Path(part)/spec['file']
                draw_card(spec,stage)
                identity=sha256(stage.read_bytes()).digest()
                if not self.store.heartbeat(token,lease):
                    return
                final=self.root/spec['file']
                os.link(stage,final)
                if sha256(final.read_bytes()).digest()!=identity:
                    raise ValueError('Reopened PNG bytes did not match the verified card')
                saved=1
            progress=f"Rendered and reopened {spec['file']} ({spec['width']} × {spec['height']}). Nothing was uploaded."
            self.store.progress(token,'running','waiting_verification',progress,saved,lease=lease)
            self.store.progress(token,'waiting_verification','complete',progress,saved)
        except Exception as error:
            try:
                self.store.progress(token,'running','failed',str(error)[:240],saved,lease=lease)
            except RuntimeError:
                pass

    def close(self):
        self.pool.shutdown(wait=False)
