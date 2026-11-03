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
