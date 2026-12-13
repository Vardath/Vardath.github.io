"""Route an explicitly named local project without changing any active workspace."""
from concurrent.futures import Future
from pathlib import Path
from stat import S_ISDIR
import re
from threading import RLock

TARGET=re.compile(r'(?i)^(?P<request>.+?)\s+(?:in|inside)\s+'
                  r'(?:(?P<new>(?:a\s+)?new\s+(?:project\s+)?folder\s+)|(?:(?:the\s+)?(?:project\s+)?folder\s+))?'
                  r'(?:(?P<quote>["\x27])(?P<quoted>[^\r\n]+)(?P=quote)|(?P<drive>[A-Z]:[\\/][^?\r\n]+?))\s*[.!?]?$')
NEW_FOLDER=re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9_. -]{0,78}[A-Za-z0-9_-])?')


def finished(message):
    result=Future()
    result.set_result(message)
    return result


class ProjectDispatch:
    def __init__(self, home, create, registry=None, check_new=None):
        self.home=home
        self._create=create
        self._registry=registry
        self._check_new=check_new
        self._children={}
        self._identities={}
        self._lock=RLock()
        if hasattr(home,'named_status_owner'):
            home.named_status_owner=self._named_status_owner

    @staticmethod
    def identify(target):
        entry=target.stat()
        if not S_ISDIR(entry.st_mode):
            raise ValueError('Expected a directory')
        return (str(entry.st_dev),str(entry.st_ino)) if entry.st_ino else None

    def restore(self):
        if self._registry is None:
            return ()
        with self._lock:
            for row in self._registry.named_projects(self.home.project,self.home.chat):
                raw=row['target_path']
                try:
                    path=Path(raw)
                    if not path.is_absolute() or raw.startswith(('\\\\','//')) or path==Path(path.anchor):
                        continue
                    target=path.resolve(strict=True)
                    if target!=path or str(target).startswith(('\\\\','//')):
                        continue
                    if self.identify(target)!=(row['device_id'],row['directory_id']):
                        continue
                    if target not in self._children:
                        self._children[target]=self._create(target)
                        self._identities[target]=(row['device_id'],row['directory_id'])
                except (OSError,ValueError,RuntimeError):
                    continue
            return tuple(self._children)

    def _new_project(self,path,local_body):
        if self._check_new is None:
            raise ValueError('This Cobble session is not configured to start a new project folder')
        rejection=self._check_new(local_body)
        if rejection:
            raise ValueError(rejection)
        from .go_build import RESERVED
        if (path==Path(path.anchor) or '..' in path.parts or not NEW_FOLDER.fullmatch(path.name)
                or path.name.partition('.')[0].casefold() in RESERVED):
            raise ValueError('Name a simple Windows folder under an existing local directory')
        parent=path.parent.resolve(strict=True)
        if parent!=path.parent or not parent.is_dir():
            raise ValueError('Choose an existing local parent directory, not a linked folder')
        if self._registry is not None and any(Path(row['target_path'])==path for row in
                self._registry.named_projects(self.home.project,self.home.chat)):
            raise ValueError('This path already has project history; choose a new name')
        try:
            path.mkdir(exist_ok=False)
        except FileExistsError as error:
            raise ValueError('That new project folder already exists; choose another name') from error
        if path.resolve(strict=True)!=path:
            raise ValueError('The new path did not resolve to the requested folder')
        return path

    def submit(self, text):
        match=TARGET.fullmatch(text.strip())
        if match is None:
            return self.home.submit(text)
        raw=match['quoted'] or match['drive']
        path=Path(raw)
        # Relative names stay with normal language chat; never guess a destination.
        if not path.is_absolute():
            if match['new']:
                return finished('Use an absolute local path for the new project folder. No job was started.')
            if raw.startswith(('\\\\','//')):
                return finished('Choose an existing local project folder, not a network folder. No job was started.')
            return self.home.submit(text)
        if raw.startswith(('\\\\','//')):
            return finished('Choose an existing local project folder, not a network folder. No job was started.')
        local_body=match['request']
        try:
            with self._lock:
                if match['new']:
                    try:
                        target=self._new_project(path,local_body)
                    except ValueError as error:
                        return finished(f'{error}. No job was started.')
                else:
                    target=path.resolve(strict=True)
                if not target.is_dir() or target==Path(target.anchor) or str(target).startswith(('\\\\','//')):
                    return finished('Choose an existing local project folder, not a drive root or network folder. No job was started.')
                if self.home.project==str(target):
                    controller=self.home
                else:
                    identity=self.identify(target)
                    if (self._registry is not None and identity is not None
                        and not self._registry.register_named_project(self.home.project,self.home.chat,str(target),identity)):
                        return finished('That folder has changed identity since it was named. Cobble did not reopen its previous jobs or monitoring.')
                    controller=self._children.get(target)
                    if controller is None:
                        controller=self._create(target)
                        self._children[target]=controller
                        self._identities[target]=identity
            queued=controller.submit(local_body,original=text)
        except (OSError,ValueError):
            return finished('I could not open that local project folder. No job was started.')
        output=Future()
        def answer(done):
            try:
                output.set_result(f'In {target}: {done.result()}')
            except Exception as error:
                output.set_exception(error)
        queued.add_done_callback(answer)
        return output

    def _named_status_owner(self,token):
        """Read an exact known job, never route edits or start work."""
        for owner in self.controllers():
            if owner is self.home or owner.chat!=self.home.chat:
                continue
            if owner.store.latest_work(owner.project,owner.chat,token) is not None:
                return owner
        return None

    def inspect_monitors(self):
        events=[]
        for owner in self.controllers():
            current=((owner.reminders.dispatch() if owner.reminders is not None else ())+
                     (owner.file_watch.check() if owner.file_watch is not None else ()))
            events.extend(current if owner is self.home else (f'In {owner.project}: {event}' for event in current))
        return tuple(events)

    def controllers(self):
        with self._lock:
            active=[]
            for target,controller in self._children.items():
                try:
                    if target.resolve(strict=True)==target and self.identify(target)==self._identities[target]:
                        active.append(controller)
                except (OSError,ValueError,RuntimeError):
                    continue
            return (self.home,*active)

    def close(self):
        with self._lock:
            controllers=(self.home,*self._children.values())
            self._children.clear()
            self._identities.clear()
        for controller in controllers:
            controller.close()
