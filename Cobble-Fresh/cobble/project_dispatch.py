"""Route an explicitly named local project without changing any active workspace."""
from concurrent.futures import Future
from pathlib import Path
import re
from threading import RLock

TARGET=re.compile(r'(?i)^(?P<request>.+?)\s+(?:in|inside)\s+(?:(?:the\s+)?(?:project\s+)?folder\s+)?(?:(?P<quote>["\x27])(?P<quoted>[^\r\n]+)(?P=quote)|(?P<drive>[A-Z]:[\\/][^?\r\n]+?))\s*[.!?]?$')


def finished(message):
    result=Future()
    result.set_result(message)
    return result


class ProjectDispatch:
    def __init__(self, home, create):
        self.home=home
        self._create=create
        self._children={}
        self._lock=RLock()

    def submit(self, text):
        match=TARGET.fullmatch(text.strip())
        if match is None:
            return self.home.submit(text)
        raw=match['quoted'] or match['drive']
        path=Path(raw)
        # Relative names stay with normal language chat; never guess a destination.
        if not path.is_absolute():
            if raw.startswith(('\\\\','//')):
                return finished('Choose an existing local project folder, not a network folder. No job was started.')
            return self.home.submit(text)
        if raw.startswith(('\\\\','//')):
            return finished('Choose an existing local project folder, not a network folder. No job was started.')
        try:
            target=path.resolve(strict=True)
            if not target.is_dir() or target==Path(target.anchor) or str(target).startswith(('\\\\','//')):
                return finished('Choose an existing local project folder, not a drive root or network folder. No job was started.')
            local_body=match['request']
            with self._lock:
                if self.home.project==str(target):
                    controller=self.home
                else:
                    controller=self._children.get(target)
                    if controller is None:
                        controller=self._create(target)
                        self._children[target]=controller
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

    def controllers(self):
        with self._lock:
            return (self.home,*self._children.values())

    def close(self):
        with self._lock:
            controllers=(self.home,*self._children.values())
            self._children.clear()
        for controller in controllers:
            controller.close()
