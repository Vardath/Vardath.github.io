from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cobble.project_dispatch import ProjectDispatch, finished


class FakeReception:
    def __init__(self,project):
        self.project=str(project)
        self.messages=[]
        self.closed=False

    def submit(self,text,*,original=None):
        self.messages.append((text,original))
        return finished('recorded')

    def close(self):
        self.closed=True


class NamedProjectTest(unittest.TestCase):
    def test_two_scopes_and_no_implicit_default_change(self):
        with TemporaryDirectory() as data:
            base=Path(data).resolve()
            home=FakeReception(base/'first')
            target=base/'second project'
            target.mkdir()
            children=[]
            def create(location):
                child=FakeReception(location)
                children.append(child)
                return child
            dispatch=ProjectDispatch(home,create)
            name='Build a local web report from sales.csv in "'+str(target)+'".'
            self.assertIn(str(target),dispatch.submit(name).result())
            dispatch.submit('How is the build going?').result()
            follow='Check progress in folder "'+str(target)+'".'
            dispatch.submit(follow).result()
            self.assertEqual(len(children),1)
            self.assertEqual(children[0].messages,[
                ('Build a local web report from sales.csv',name),('Check progress',follow)])
            self.assertEqual(home.messages,[('How is the build going?',None)])
            dispatch.close()
            self.assertTrue(home.closed and children[0].closed)

    def test_missing_and_network_targets_are_not_dispatched(self):
        with TemporaryDirectory() as data:
            root=Path(data).resolve()
            home=FakeReception(root)
            dispatch=ProjectDispatch(home,lambda _:self.fail('unexpected project'))
            for path in (str(root/'missing'),r'\\file-host\share',str(Path(root.anchor))):
                message='Build the project in "'+path+'".'
                self.assertIn('No job was started',dispatch.submit(message).result())
            self.assertEqual(home.messages,[])
            relative='Do you think that should be in "src"?'
            self.assertEqual(dispatch.submit(relative).result(),'recorded')
            self.assertEqual(home.messages,[(relative,None)])
            dispatch.close()

    def test_restore_is_scoped_and_replaced_directory_is_not_reopened(self):
        from cobble.state import State
        with TemporaryDirectory() as data:
            root=Path(data).resolve()
            state=State(root/'state.sqlite')
            first=root/'first'
            first.mkdir()
            second=root/'second'
            second.mkdir()
            def make(home_chat):
                home=FakeReception(first)
                home.chat=home_chat
                return ProjectDispatch(home,FakeReception,registry=state)
            request='Check progress in folder "'+str(second)+'".'
            scope=make('main')
            if scope.identify(second) is None:
                self.skipTest('filesystem does not provide a durable directory identity')
            self.assertIn(str(second),scope.submit(request).result())
            scope.close()
            other=make('other')
            self.assertEqual(other.restore(),())
            other.close()
            resumed=make('main')
            self.assertEqual(resumed.restore(),(second,))
            self.assertEqual(len(resumed.controllers()),2)
            second.rename(root/'old-second')
            second.mkdir()
            self.assertEqual(len(resumed.controllers()),1)
            self.assertIn('changed identity',resumed.submit(request).result())
            resumed.close()
            latest=make('main')
            self.assertEqual(latest.restore(),())
            latest.close()
