from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from cobble.source_dispatch import SourceDispatch

class SourceDispatchTest(TestCase):
    def test_existing_project_language_routes_but_ambiguous_sources_do_not_start(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            class Worker:
                route=None
                def enqueue(self,request,*,original_request):
                    self.route=(request,original_request)
                    return 'Accepted'
            go,csharp,python=Worker(),Worker(),Worker()
            source=SourceDispatch(root,go=go,csharp=csharp,python=python)
            user='Can you build this project as sample.exe?'
            self.assertIn('no recognised',source.enqueue(user))
            (root/'go.mod').write_text('module example.org/test')
            self.assertEqual(source.enqueue(user),'Accepted')
            self.assertEqual(go.route,('Build this Go application as sample.exe.',user))
            (root/'main.py').write_text('pass\n')
            self.assertIn('several local project languages',source.enqueue(user))
            self.assertIsNone(python.route)
            self.assertIsNone(csharp.route)


    def test_conventional_cpp_routing_does_not_guess_in_mixed_project(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'main.cpp').write_text('int main() { return 0; }',encoding='utf-8')
            class Worker:
                def enqueue(self,request,*,original_request=None):
                    return request,original_request
            native=Worker()
            route=SourceDispatch(root,go=None,csharp=None,python=None,native=native)
            owner='Build this project as meter.exe.'
            self.assertEqual(route.enqueue(owner),('Build this C++ project as meter.exe.',owner))
            (root/'main.c').write_text('int main(void) { return 0; }',encoding='utf-8')
            self.assertIn('several local project languages',route.enqueue(owner))
            explicit='Build this C project as meter.exe.'
            self.assertEqual(route.enqueue(explicit),(explicit,None))
