"""Route a requested executable build using observed, local project evidence."""
from pathlib import Path
import re

from .native_source import ENTRY

BUILD=re.compile(r'(?i)(?:please |can you |could you )?(?:build|compile|package) (?:this |the )?'
                 r'(?:local )?(?:project|app|application) (?:as|into) ["\']?([a-z][a-z0-9_-]{0,38})\.exe["\']?[.!?]?')


def source_kind(root):
    root=Path(root).resolve(strict=True)
    matches=set()
    for count,child in enumerate(root.iterdir(),1):
        if count>800:
            raise ValueError('This workspace has too many top-level items to select a language confidently')
        if child.is_symlink() or not child.is_file():
            continue
        name=child.name.casefold()
        if name in ENTRY['C']:
            matches.add('C')
        elif name in ENTRY['C++']:
            matches.add('C++')
        elif name=='go.mod':
            matches.add('Go')
        elif name.endswith(('.csproj','.cs')):
            matches.add('C#')
        elif name in ('pyproject.toml','main.py','__main__.py'):
            matches.add('Python')
    return tuple(sorted(matches))


class SourceDispatch:
    def __init__(self,root,*,go,python,csharp,native=None):
        self.root=Path(root).resolve(strict=True)
        self.native=native
        self.routes={'Go':(go,'Build this Go application'),
                     'C#':(csharp,'Build this C# application'),
                     'Python':(python,'Package this Python application'),
                     'C':(native,'Build this C project'),
                     'C++':(native,'Build this C++ project')}

    def enqueue(self,request):
        matched=BUILD.fullmatch(request.strip())
        if matched is None:
            return self.native.enqueue(request) if self.native is not None else None
        try:
            languages=source_kind(self.root)
        except (OSError,ValueError) as error:
            return f'No executable job was queued: {error}.'
        if not languages:
            return 'No executable job was queued. I found no recognised local C, C++, Go, C#, or standard-library Python source entry points.'
        if len(languages)!=1:
            return ('No executable job was queued. I found several local project languages: '+
                    ', '.join(languages)+'. Name which project language you want to build.')
        worker,command=self.routes[languages[0]]
        if worker is None:
            return f'The {languages[0]} builder is not configured. No executable job was queued.'
        # Pass the exact original alongside the trusted internal route. The owner wording
        # is retained in work state even though dispatch had to resolve the language.
        return worker.enqueue(f'{command} as {matched[1]}.exe.',original_request=request)

    def close(self):
        if self.native is not None:
            self.native.close()
