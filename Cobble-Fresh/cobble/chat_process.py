"""Keep the local conversation engine outside the GUI process."""
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Lock


class ChatProcessStopped(RuntimeError):
    pass


def _command(model):
    loader = globals().get('__loader__')
    archive = getattr(loader, 'archive', None)
    package = archive if archive else str(Path(__file__).resolve().parents[1])
    return [sys.executable, '-I', '-X', 'faulthandler', '-c',
            'import sys; sys.path.insert(0,sys.argv[1]); from cobble.chat_process import serve; serve(sys.argv[2])',
            package, str(model)]


class ChatProcess:
    """One lazy, reusable native model process shared by the app's chat views."""

    def __init__(self, model, *, command=None):
        self._model = model
        self._command = command
        self._child = None
        self._closed = False
        self._state = Lock()
        self._conversation = Lock()

    @property
    def available(self):
        return self._model is not None or self._command is not None

    def _start(self):
        with self._state:
            if self._closed:
                raise ChatProcessStopped('The local chat process was closed.')
            if self._child is not None:
                if self._child.poll() is None:
                    return self._child
                stale,self._child=self._child,None
                self._stop(stale)
            if self._model is None and self._command is None:
                raise ValueError('Local model directory is not configured')
            self._child = subprocess.Popen(
                self._command or _command(self._model), stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL if sys.stderr is None else None,
                text=True, encoding='utf-8', bufsize=1,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            return self._child

    @staticmethod
    def _stop(process):
        try:
            if process.poll() is None:
                process.kill()
            process.wait()
        finally:
            process.stdin.close()
            process.stdout.close()

    def _discard(self, process):
        with self._state:
            if self._child is not process:
                return
            self._child = None
        self._stop(process)

    def answer(self, frames, question, *, system=None, max_tokens=160,
               memories=(), documents=()):
        request = dict(frames=[dict(row) for row in frames], question=question, system=system,
                       max_tokens=max_tokens, memories=[dict(row) for row in memories],
                       documents=[dict(row) for row in documents])
        with self._conversation:
            process = self._start()
            try:
                process.stdin.write(json.dumps(request, ensure_ascii=True) + '\n')
                process.stdin.flush()
                line = process.stdout.readline()
                if not line.endswith('\n'):
                    raise ValueError('Incomplete local model response')
                response = json.loads(line)
                if not isinstance(response, dict) or set(response) not in ({'answer'}, {'error'}):
                    raise ValueError('Unrecognized local model response')
                if 'answer' in response and not isinstance(response['answer'], str):
                    raise ValueError('Invalid local model response')
            except (OSError, UnicodeError, ValueError):
                self._discard(process)
                status=process.returncode
                detail='The local model process stopped before answering.'
                if status not in (None,0):
                    detail+=f' Process exit code: {status}.'
                    if os.name=='nt':
                        detail+=f' Windows status: 0x{status & 0xffffffff:08X}.'
                raise ChatProcessStopped(detail) from None
            if 'error' in response:
                raise ValueError('The local model could not generate a response')
            return response['answer']

    def close(self):
        with self._state:
            if self._closed:
                return
            self._closed = True
            process, self._child = self._child, None
        if process is not None:
            self._stop(process)


def serve(model):
    from .reception import OpenVINOChat

    # A failure or native diagnostic on the ordinary stdout stream must not
    # become a valid model answer. The dedicated copy carries only JSON.
    with os.fdopen(os.dup(sys.stdout.fileno()), 'w', encoding='utf-8', buffering=1) as wire:
        with open(os.devnull, 'wb') as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())
        chat = OpenVINOChat(model)
        for raw in sys.stdin:
            try:
                request = json.loads(raw)
                if set(request) != {'frames','question','system','max_tokens','memories','documents'}:
                    raise ValueError('Unexpected local model request')
                result = {'answer': chat.answer(**request)}
            except (ImportError, OSError, RuntimeError, TypeError, ValueError):
                result = {'error': 'generation_failed'}
            wire.write(json.dumps(result, ensure_ascii=True) + '\n')
