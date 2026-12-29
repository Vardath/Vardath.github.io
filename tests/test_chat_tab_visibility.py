import tempfile
import unittest
from pathlib import Path
from types import MethodType,SimpleNamespace
from unittest.mock import Mock,patch
import tkinter as tk
import desktop_app
from deepthort_local.job_queue import ChatRegistry


class Notebook:
    def __init__(self):
        self.rows=[];self.frame={};self.current=None
    def tabs(self):return list(self.frame)
    def nametowidget(self,name):return self.frame[name]
    def forget(self,name):
        self.rows.remove(name);del self.frame[name]
    def add(self,widget,text):
        self.rows.append(id(widget));self.frame[id(widget)]=widget
    def select(self,index=None):
        if index is None:return self.current
        self.current=self.rows[index]
    def index(self,value):
        if value=='@25,5':return 1
        raise tk.TclError('No tab at coordinates')


class ChatTabsTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        self.store=ChatRegistry(Path(d.name)/'chats.sqlite3')
        self.old=self.store.create('project','Old discussion')
        self.recent=self.store.create('project','Recent job')
        self.foreign=self.store.create('another','Other project')
        a=self.app=SimpleNamespace(_visible_chats={},chat_ids=[],current_chat=None,chat_tabs=Notebook(),
            chats=self.store,project='project',_reload_chat=Mock(),input=Mock(),attachments=[],
            imported_spec_source=None,reply_notice=Mock(),tabs=Mock(),_cancel_chat_replies=Mock())
        a.input.get.return_value=''
        a._project_key=lambda:a.project
        for method in ('_refresh_chats','_show_chat_tab','_hide_chat_tab','_pick_conversation',
                       '_chat_tab_menu','_navigate_recorded_chat','_hide_current_chat_tab'):
            setattr(a,method,MethodType(getattr(desktop_app.DeepThorTDesktop,method),a))
        patcher=patch.object(desktop_app.ttk,'Frame',side_effect=lambda *a:Mock())
        patcher.start();self.addCleanup(patcher.stop)

    def test_startup_leaves_saved_threads_in_history(self):
        self.app._refresh_chats()
        self.assertEqual(self.app.chat_ids,[])
        self.assertIsNone(self.app.current_chat)
        self.assertEqual(len(self.store.list('project')),2)
        with patch.object(desktop_app,'SearchPicker') as picker:
            self.app._pick_conversation()
            rows=picker.call_args.args[2]
            self.assertEqual([ident for ident,_ in rows],[self.old,self.recent])
            picker.call_args.args[3](self.old)
        self.assertEqual(self.app.chat_ids,[self.old])

    def test_right_click_closes_clicked_tab_not_selected_and_keeps_work(self):
        a=self.app
        a._show_chat_tab(self.old);a._show_chat_tab(self.recent);a._show_chat_tab(self.old)
        self.assertEqual(a.current_chat,self.old)
        with patch.object(desktop_app.tk,'Menu') as menu:
            a._chat_tab_menu(SimpleNamespace(x=25,y=5,x_root=25,y_root=5))
            opts=menu.return_value.add_command.call_args_list[0].kwargs
            self.assertEqual(opts['label'],'Close this tab')
            opts['command']()
        self.assertEqual(a.chat_ids,[self.old]);self.assertEqual(a.current_chat,self.old)
        a._cancel_chat_replies.assert_not_called()
        self.assertEqual(self.store.closed('project'),[])
        self.assertEqual(len(self.store.list('project')),2)

    def test_close_last_stays_empty_and_exact_queue_navigation_can_reopen(self):
        a=self.app
        a._show_chat_tab(self.recent);a._hide_current_chat_tab();a._refresh_chats()
        self.assertEqual(a.chat_ids,[])
        self.assertFalse(a._navigate_recorded_chat(self.foreign,a.reply_notice))
        self.assertTrue(a._navigate_recorded_chat(self.recent,a.reply_notice))
        self.assertEqual(a.chat_ids,[self.recent])

    def test_current_unsent_draft_blocks_hiding_that_tab(self):
        a=self.app
        a._show_chat_tab(self.old);a.input.get.return_value='An unfinished draft'
        with patch.object(desktop_app.messagebox,'showinfo') as info:
            a._hide_current_chat_tab()
        info.assert_called_once();self.assertEqual(a.current_chat,self.old)
        a._cancel_chat_replies.assert_not_called()

if __name__=='__main__':unittest.main()
