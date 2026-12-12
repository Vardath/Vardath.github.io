"""A scoped visual reviewer that passes verified file observations to project work."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Event,Thread

from .formula_build import unique_mapping,WIN_NAMES
from .video import digest,local_file
from .vision import FORMATS,analyze_image,image_source
from .work_receipt import Submitted

REQUEST=re.compile(r'(?i)(?:please )?(?:inspect|review|analyse|analyze) (?:a |the )?(?:local )?image from '
                   r'["\']?([A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.json)["\']?[.!]?')
NAME=re.compile(r'[A-Za-z0-9][A-Za-z0-9_. -]{0,95}\Z')


def visual_spec(root,file,*,allowed_missing=()):
    descriptor=local_file(root,file,{'.json'})
    with descriptor.open('rb') as stream:
        raw=stream.read(8193)
    if len(raw)>8192:
        raise ValueError('The visual review specification exceeds 8 KiB')
    config=json.loads(raw,object_pairs_hook=unique_mapping)
    if type(config) is not dict or set(config)!={'image','question','report'}:
        raise ValueError('A local visual review needs an image, question, and report filename')
    image,question,report=(config[k] for k in ('image','question','report'))
    if (type(image) is not str or not NAME.fullmatch(image) or Path(image).suffix.casefold() not in FORMATS or
            type(report) is not str or not NAME.fullmatch(report) or Path(report).suffix.lower()!='.json' or
            type(question) is not str or not 2<=len(question.strip())<=1000):
        raise ValueError('Choose a local image, short question, and a new JSON report filename')
    if any(Path(n).stem.casefold() in WIN_NAMES for n in (image,report)):
        raise ValueError('The review uses a Windows-reserved filename')
    if image not in allowed_missing:
        local_file(root,image,set(FORMATS))
    return image,question.strip(),report


class VisualWorker:
    def __init__(self,store,project,chat,root,checkpoint=None,admission=None):
        self.store,self.project,self.chat=store,project,chat
        self.root=Path(root).resolve(strict=True)
        self.checkpoint=Path(checkpoint) if checkpoint is not None else None
        self.admission=admission
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-visual-review')

    def enqueue(self,request,*,bundle_parent=None,verified_inputs=None):
        match=REQUEST.fullmatch(request.strip())
        if match is None:
            return None
        if not self.checkpoint or not self.checkpoint.is_dir():
            return 'No visual review queued. Set up the supported local image model first.'
        try:
            selected=visual_spec(self.root,match[1])
            image=selected[0]
            _,content,_=image_source(self.root,image)
            identity=sha256(content).hexdigest()
            expected=(verified_inputs or {}).get(image)
            if expected is not None and expected!=identity:
                raise ValueError('The image no longer matches the upstream verified output')
            final=self.root/selected[2]
            if final.exists() or final.is_symlink():
                raise ValueError('An existing evidence report will not be overwritten')
        except (OSError,ValueError,UnicodeError) as error:
            return f'No visual review queued: {error}.'
        token=self.store.register_work(self.project,self.chat,request,1,bundle_parent=bundle_parent)
        self.pool.submit(self.build,token,selected,identity)
        return Submitted(f'Job #{token} will inspect the local image and save a scoped observation.',token)

    def build(self,token,spec,identity):
        lease=self.store.claim_work(token)
        if not lease:
            return
        done=Event()
        def renew():
            while not done.wait(20):
                if not self.store.heartbeat(token,lease):
                    return
        pulse=Thread(target=renew,daemon=True)
        pulse.start()
        saved=0
        image,question,filename=spec
        try:
            with self.admission if self.admission is not None else nullcontext():
                if not self.store.heartbeat(token,lease):
                    return
                data=analyze_image(self.root,image,question,self.checkpoint,expected_sha256=identity)
            path=local_file(self.root,image,set(FORMATS))
            if data['image_sha256']!=identity or digest(path)!=identity:
                raise ValueError('The observed image was changed before its report could be saved')
            with TemporaryDirectory(prefix='.visual-review-',dir=self.root) as temporary:
                staged=Path(temporary)/filename
                staged.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
                if not self.store.heartbeat(token,lease):
                    return
                final=self.root/filename
                if not self.store.publish_work(token,lease,lambda:os.link(staged,final)):
                    return
                if json.loads(final.read_bytes())!=json.loads(staged.read_bytes()):
                    raise OSError('Reopened visual report changed')
                saved=1
            detail=f'Saved {filename} with a local model observation of the exact image bytes. Interpretation is not independent proof.'
            self.store.progress(token,'running','waiting_verification',detail,saved,lease=lease)
            self.store.progress(token,'waiting_verification','complete',detail,saved)
        except Exception as error:
            try:
                self.store.progress(token,'running','failed',str(error)[:300],saved,lease=lease)
            except RuntimeError:
                pass
        finally:
            done.set()
            pulse.join(1)

    def close(self):
        self.pool.shutdown(wait=False)
