import contextlib, io, sys, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'frontend'))
import cli, extension_control

class ExtensionCliTest(unittest.TestCase):
 def test_terminal_restoration_uses_recorded_user_state(self):
  record={'enabled':False,'disabled':False}
  status={'uninstalling':True,'upgrading':False,'paused_count':0,'pending':[],'extension_record':record}
  output=io.StringIO()
  with patch.object(sys,'argv',['memory-rescue','restore-extension']), patch.object(cli.client,'status',return_value=status), patch.object(extension_control,'restore',return_value='restored') as restore, contextlib.redirect_stdout(output):
   self.assertEqual(cli.main(),0)
  restore.assert_called_once_with(cli.client,record)
  self.assertIn('restored',output.getvalue())
 def test_terminal_restoration_cannot_abandon_pauses(self):
  status={'uninstalling':True,'paused_count':1,'pending':[],'extension_record':{}}
  with patch.object(sys,'argv',['memory-rescue','restore-extension']), patch.object(cli.client,'status',return_value=status), patch.object(extension_control,'restore') as restore, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
   self.assertEqual(cli.main(),1)
  restore.assert_not_called()
