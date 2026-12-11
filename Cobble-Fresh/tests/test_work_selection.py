import unittest
from cobble.work_selection import Option, allowed_steps, choose_that_exists

class WorkSelection(unittest.TestCase):
    def test_model_cannot_select_existing_finished_or_unavailable_prerequisite(self):
        options=(Option('integrate_docx','memory_documentation','Add real text extraction'),
                 Option('native_installer','windows_release','Create the real installer',('windows_native',)),
                 Option('native_docs','memory_documentation','Open native document',('windows_native',)))
        scope=allowed_steps('memory_documentation',options,())
        self.assertEqual(choose_that_exists('{"next_step":"integrate_docx"}',scope),options[0])
        for packet in ('{"next_step":"native_docs"}','{"next_step":"optional_godot_zip"}',
                       '{"next_step":"native_installer"}','{"next_step":"integrate_docx","ship":true}'):
            with self.assertRaises(ValueError):
                choose_that_exists(packet,scope)
