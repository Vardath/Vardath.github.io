"""Actual Tk controls with no external network; run on native Windows."""
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch
from deepthort_local.gpt_watchdog_dialog import show

def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)

class UiTests(unittest.TestCase):
    def test_dialog_off_then_enable_manual_and_close_without_api(self):
        with TemporaryDirectory() as tmp:
            root=tk.Tk()
            try:
                root._project_key=lambda:'fixture project'
                root.current_chat='fixture chat'
                root.jobs=SimpleNamespace(path=Path(tmp)/'jobs.sqlite3')
                root.conversations=SimpleNamespace(path=Path(tmp)/'requests.sqlite3')
                with patch('deepthort_local.gpt_watchdog_dialog.messagebox.askyesno',return_value=True) as consent, \
                     patch('deepthort_local.gpt_watchdog.http.client.HTTPSConnection') as network:
                    show(root,Path(tmp));root.update()
                    dialog=root._gpt_watchdog_dialog
                    buttons={w.cget('text'):w for w in descendants(dialog) if isinstance(w,ttk.Button)}
                    self.assertEqual(str(buttons['Check now'].cget('state')),'disabled')
                    self.assertEqual(str(buttons['Stop'].cget('state')),'disabled')
                    network.assert_not_called();consent.assert_not_called()
                    entries=[w for w in descendants(dialog) if isinstance(w,ttk.Entry)]
                    self.assertEqual(entries[0].cget('show'),'*')
                    entries[0].insert(0,'sk-fixture_12345678901234567890')
                    buttons['Enable'].invoke();root.update()
                    consent.assert_called_once()
                    self.assertEqual(entries[0].get(),'')
                    self.assertEqual(str(buttons['Check now'].cget('state')),'normal')
                    network.assert_not_called()
                    buttons['Stop'].invoke();root.update()
                    self.assertEqual(str(buttons['Check now'].cget('state')),'disabled')
                    buttons['Close'].invoke();root.update()
                    self.assertIsNone(root._gpt_watchdog_dialog)
                    network.assert_not_called()
            finally:
                root.destroy()
