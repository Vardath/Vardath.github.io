import unittest
from cobble.ui.workspace import _wire_composer


class EntryDouble:
    def __init__(self):
        self.text=''
        self.modified=False
        self.bindings={}
        self.height=1

    def bind(self,name,callback):
        self.bindings[name]=callback

    def index(self,index):
        assert index=='end-1c'
        return f'{1+self.text.count(chr(10))}.0'

    def edit_modified(self,value=None):
        if value is None:
            return self.modified
        self.modified=value

    def configure(self,*,height):
        self.height=height

    def get(self,start,end):
        assert (start,end)==('1.0','end-1c')
        return self.text

    def delete(self,start,end):
        assert (start,end)==('1.0','end')
        self.text=''
        self.modified=True

    def tag_ranges(self,mark):
        return ()

    def insert(self,where,body):
        assert where=='insert'
        self.text+=body
        self.modified=True

    def see(self,where):
        assert where=='insert'


class MultilineComposer(unittest.TestCase):
    def test_single_line_and_exact_long_multiline_dispatch(self):
        entry=EntryDouble()
        messages=[]
        send=_wire_composer(entry,messages.append)
        entry.text='Status?'
        self.assertEqual(send(),'break')
        self.assertEqual(messages,['Status?'])
        entry.text='Build a Windows application.  '
        self.assertEqual(entry.bindings['<Shift-Return>'](None),'break')
        self.assertEqual(entry.text,'Build a Windows application.  \n')
        self.assertEqual(len(messages),1)
        brief=entry.text+'\n## Kōrero 🧩\n'+('An exact line, with two trailing spaces.  \n'*2100)+'\n'
        entry.text=brief
        entry.bindings['<<Modified>>'](None)
        self.assertEqual(entry.height,6)
        self.assertEqual(entry.bindings['<Return>'](None),'break')
        self.assertEqual(messages[-1].encode(),brief.encode())
        self.assertEqual(entry.text,'')
        entry.bindings['<<Modified>>'](None)
        self.assertEqual(entry.height,1)
        entry.text='  \n'
        self.assertEqual(send(),'break')
        self.assertEqual(len(messages),2)
