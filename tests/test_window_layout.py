import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'frontend'))

try:
 import gi
 gi.require_version('Gtk', '4.0')
 from gi.repository import Gtk, Gdk
 import frontend
except (ImportError, ValueError):
 Gtk = None

@unittest.skipUnless(Gtk and os.environ.get('DISPLAY'), 'GTK display required')
class WindowLayoutTest(unittest.TestCase):
 def setUp(self):
  Gtk.init_check()
  if not Gdk.Display.get_default(): self.skipTest('GTK display unavailable')
  self.app = frontend.Rescue()
  self.app.set_application_id("io.github.memoryrescue.Test" + self._testMethodName)
  self.app.register(None)
  with patch.object(self.app, 'poll'), patch.object(self.app, 'poll_integration'), patch('gi.repository.GLib.timeout_add'), patch('gi.repository.GLib.timeout_add_seconds'), patch.dict(sys.modules, {'tray': None, 'workspace': None}):
   self.app.activate_ui()
 def tearDown(self):
  self.app.window.destroy()
  self.app.quit()
 def test_settings_has_own_page_and_recovery_returns_home(self):
  self.app.pages.set_visible_child_name('settings')
  self.assertEqual(self.app.pages.get_visible_child_name(), 'settings')
  with patch.object(self.app, 'manage_extension'):
   self.app.render({'mode':'observe', 'configured_mode':'observe', 'dialog_required':True, 'can_close':False})
  self.assertEqual(self.app.pages.get_visible_child_name(), 'home')

 def test_application_details_are_collapsed_and_scopes_remain_separate(self):
  status={'applications':[{'id':'a','label':'Editor','unit':'app-editor-a.scope','memory':1024,'swap':2048,'eligible':True}, {'id':'b','label':'Editor','unit':'app-editor-b.scope','memory':512,'eligible':True}]}
  self.app.render_lists(status)
  self.assertEqual(len(self.app.rows), 2)
  row=self.app.rows['a']
  self.assertFalse(row['details'].get_expanded())
  self.assertNotIn('scope', row['label'].get_text())
  self.assertIn('app-editor-a.scope', row['sub'].get_text())

 def test_maintenance_is_in_collapsed_settings_details(self):
  self.assertFalse(self.app.maintenance.get_expanded())
  self.assertIsNotNone(self.app.maintenance.get_child())
  self.assertEqual(self.app.pages.get_visible_child_name(), 'home')

 def test_empty_warnings_do_not_leave_blank_space(self):
  with patch.object(self.app, 'manage_extension'):
   self.app.render({'mode':'observe', 'configured_mode':'observe', 'can_close':True})
  self.assertFalse(self.app.warning.get_visible())
  self.assertIn('Monitoring only', self.app.settings_label.get_text())
