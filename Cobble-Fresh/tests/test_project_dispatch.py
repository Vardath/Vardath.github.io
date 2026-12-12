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

    def test_named_job_keeps_exact_owner_turn_separate_from_the_worker_instruction(self):
        from cobble.reception import Reception
        from cobble.software_work import WorkHub
        from cobble.state import State
        from cobble.web_report import WebReportWorker

        with TemporaryDirectory() as data:
            base=Path(data).resolve()
            home=base/'home'
            target=base/'named project'
            home.mkdir()
            target.mkdir()
            (target/'inventory.csv').write_text('item,quantity\nfasteners,64\n',encoding='utf-8')
            state=State(base/'state.sqlite')
            def create(path):
                scope=str(path)
                return Reception(state,scope,'main',None,work=WorkHub(
                    web=WebReportWorker(state,scope,'main',path)))
            original=f'  Build a local web report from inventory.csv in "{target}".  '
            dispatch=ProjectDispatch(create(home),create,registry=state)
            try:
                queued=dispatch.submit(original).result(10)
                self.assertIn('Job #1',queued)
                self.assertEqual(state.work_owner_instruction(str(target),'main',1),original)
                self.assertIsNone(state.work_owner_instruction(str(home),'main',1))
                self.assertIsNone(state.work_owner_instruction(str(target),'another chat',1))
                # Keep the synthetic project and database alive until its real report finishes.
                from time import monotonic, sleep
                deadline=monotonic()+15
                while monotonic()<deadline:
                    job=state.latest_work(str(target),'main',1)
                    if job['state'] in ('complete','failed','cancelled'):
                        break
                    sleep(.025)
                self.assertEqual(job['state'],'complete',job['detail'])
                self.assertIn('<td>64</td>',(target/'inventory-report.html').read_text(encoding='utf-8'))
            finally:
                dispatch.close()
            reopened=State(state.filename)
            with reopened.db() as db:
                local=db.execute('SELECT original FROM work WHERE id=1').fetchone()[0]
            self.assertEqual(local,'Build a local web report from inventory.csv')
            follow=Reception(reopened,str(target),'main',None)
            try:
                reply=follow.submit('What did I ask for in job #1?').result(5)
                self.assertEqual(reply,'Original request for job #1:\n\n'+original)
                self.assertEqual(len(reopened.list_work(str(target),'main')),1)
            finally:
                follow.close()

    def test_new_project_creates_only_explicit_single_leaf_after_preflight(self):
        with TemporaryDirectory() as data:
            root=Path(data).resolve()
            home=FakeReception(root)
            seen=[]
            def create(path):
                child=FakeReception(path)
                seen.append(child)
                return child
            check=lambda body: None if body=='Build the supported app' else 'Unsupported new project'
            dispatch=ProjectDispatch(home,create,check_new=check)
            try:
                def start(path,body='Build the supported app'):
                    return dispatch.submit(f'{body} in a new project folder "{path}".').result()
                folder=root/'My New Project'
                self.assertIn('Unsupported new project',start(folder,'Send a response'))
                self.assertFalse(folder.exists())
                self.assertIn('No job was started',start(root/'missing parent'/'child'))
                self.assertFalse((root/'missing parent').exists())
                self.assertIn('No job was started',start('relative child'))
                self.assertIn('No job was started',start(root/'NUL.txt'))
                self.assertIn(str(folder),start(folder))
                self.assertEqual(len(seen),1)
                self.assertEqual(seen[0].messages,[('Build the supported app',
                    f'Build the supported app in a new project folder "{folder}".')])
                self.assertTrue(folder.is_dir())
                (folder/'existing.txt').write_text('keep',encoding='utf-8')
                self.assertIn('already exists',start(folder))
                self.assertEqual((folder/'existing.txt').read_text(encoding='utf-8'),'keep')
                self.assertEqual(len(seen[0].messages),1)
                self.assertEqual(home.messages,[])
            finally:
                dispatch.close()
