import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'frontend'))
import i18n


class TranslationTest(unittest.TestCase):
 def test_system_locales_and_explicit_override(self):
  for locale in ('pt_BR.UTF-8', 'pt_PT', 'pt'):
   self.assertEqual(i18n.Translator(environ={'LANG': locale}).language, 'pt_BR')
  self.assertEqual(i18n.Translator(environ={'LANG': 'fr_FR.UTF-8'}).language, 'en')
  self.assertEqual(i18n.Translator(environ={'LANGUAGE': 'fr:pt_BR', 'LANG': 'en_US'}).language, 'pt_BR')
  self.assertEqual(i18n.Translator('en', environ={'LANG': 'pt_BR'}).language, 'en')

 def test_translation_plural_fallback_and_catalog_validation(self):
  t = i18n.Translator('pt_BR')
  self.assertEqual(t.gettext('Settings'), 'Configurações')
  self.assertEqual(t.gettext('Unknown message'), 'Unknown message')
  self.assertEqual(t.ngettext('{count} application', 1), '1 aplicativo')
  self.assertEqual(t.ngettext('{count} application', 2), '2 aplicativos')
  self.assertEqual(i18n.validate_catalogs(), [])

 def test_preference_persistence_invalid_and_write_failure(self):
  with tempfile.TemporaryDirectory() as directory:
   env = {'XDG_CONFIG_HOME': directory}
   self.assertEqual(i18n.load_preference(env), 'system')
   i18n.save_preference('pt_BR', env)
   self.assertEqual(i18n.load_preference(env), 'pt_BR')
   path = Path(directory) / 'memory-rescue' / 'settings.json'
   path.write_text('{bad')
   self.assertEqual(i18n.load_preference(env), 'system')
   path.write_text(json.dumps({'language': 'unknown'}))
   self.assertEqual(i18n.load_preference(env), 'system')
   with self.assertRaises(ValueError): i18n.save_preference('unknown', env)
   with self.assertRaises(OSError): i18n.save_preference('en', {'XDG_CONFIG_HOME': '/dev/null'})

 def test_failed_replace_preserves_saved_preference_and_users_are_separate(self):
  with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
   env = {'XDG_CONFIG_HOME': first}
   i18n.save_preference('pt_BR', env)
   with patch('i18n.os.replace', side_effect=OSError('write failed')):
    with self.assertRaises(OSError): i18n.save_preference('en', env)
   self.assertEqual(i18n.load_preference(env), 'pt_BR')
   self.assertEqual(i18n.load_preference({'XDG_CONFIG_HOME': second}), 'system')

if __name__ == '__main__': unittest.main()
