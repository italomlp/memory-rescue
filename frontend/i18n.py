"""Small JSON-based translation catalog and per-user language preference."""
import json
import os
from pathlib import Path
import string
import tempfile

CATALOG_DIR = Path(__file__).resolve().parent / 'locales'
LANGUAGES = ('system', 'en', 'pt_BR')


def _catalog(language):
 try:
  with (CATALOG_DIR / (language + '.json')).open(encoding='utf-8') as stream:
   result = json.load(stream)
  return result if isinstance(result, dict) else {}
 except (OSError, ValueError):
  return {}


def resolve_language(preference='system', environ=None):
 if preference in ('en', 'pt_BR'):
  return preference
 env = os.environ if environ is None else environ
 # LANGUAGE is a colon-separated preference list; unsupported entries are skipped.
 candidates = env.get('LANGUAGE', '').split(':')
 candidates += [env.get('LC_ALL') or env.get('LC_MESSAGES') or env.get('LANG', '')]
 for candidate in candidates:
  language = candidate.split('.', 1)[0].split('@', 1)[0].replace('-', '_').lower()
  if language == 'pt' or language.startswith('pt_'):
   return 'pt_BR'
  if language == 'en' or language.startswith('en_'):
   return 'en'
 return 'en'


class Translator:
 def __init__(self, preference='system', environ=None):
  self.environ = environ
  self.english = _catalog('en')
  self.set_language(preference)

 def set_language(self, preference):
  self.preference = preference if preference in LANGUAGES else 'system'
  self.language = resolve_language(self.preference, self.environ)
  self.catalog = _catalog(self.language)

 def gettext(self, key, **params):
  value = self.catalog.get(key, self.english.get(key, key))
  if not isinstance(value, str):
   value = self.english.get(key, key)
  return value.format(**params) if params else value

 def ngettext(self, key, count, **params):
  form = 'one' if count == 1 else 'other'
  fallback = self.english.get(key, {})
  value = self.catalog.get(key, fallback)
  if not isinstance(value, dict): value = fallback
  text = value.get(form) if isinstance(value, dict) else None
  if not isinstance(text, str): text = fallback.get(form, key) if isinstance(fallback, dict) else key
  return text.format(count=count, **params)


def _path(environ=None):
 env = os.environ if environ is None else environ
 base = env.get('XDG_CONFIG_HOME', '')
 if not base or not os.path.isabs(base):
  base = os.path.join(env.get('HOME') or str(Path.home()), '.config')
 return Path(base) / 'memory-rescue' / 'settings.json'


def load_preference(environ=None):
 try:
  with _path(environ).open(encoding='utf-8') as stream: value = json.load(stream)
  language = value.get('language') if isinstance(value, dict) else None
  return language if language in LANGUAGES else 'system'
 except (OSError, ValueError):
  return 'system'


def save_preference(preference, environ=None):
 if preference not in LANGUAGES: raise ValueError('Unsupported language preference')
 path = _path(environ)
 path.parent.mkdir(parents=True, exist_ok=True)
 try:
  with path.open(encoding='utf-8') as stream: settings = json.load(stream)
  if not isinstance(settings, dict): settings = {}
 except (OSError, ValueError): settings = {}
 settings['language'] = preference
 temporary = None
 try:
  with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
   temporary = stream.name
   json.dump(settings, stream, ensure_ascii=False, indent=2)
   stream.write('\n')
  os.replace(temporary, path)
 finally:
  if temporary and os.path.exists(temporary): os.unlink(temporary)


def validate_catalogs():
 """Return catalog errors, including missing keys and placeholder mismatches."""
 errors = []
 source = _catalog('en')
 if not source: errors.append('English catalog is missing or empty')
 def fields(text):
  return {name for _, name, _, _ in string.Formatter().parse(text) if name is not None}
 for language in ('pt_BR',):
  catalog = _catalog(language)
  for key in sorted(source.keys() | catalog.keys()):
   if key not in source or key not in catalog:
    errors.append(f'{language}: missing or extra key {key!r}'); continue
   expected, actual = source[key], catalog[key]
   if isinstance(expected, dict) and isinstance(actual, dict):
    if set(expected) != {'one', 'other'} or set(actual) != {'one', 'other'}:
     errors.append(f'{language}: invalid plural forms for {key!r}'); continue
    pairs = [(expected[form], actual[form]) for form in ('one', 'other')]
   else: pairs = [(expected, actual)]
   try:
    if any(not isinstance(a, str) or not isinstance(b, str) or fields(a) != fields(b) for a, b in pairs):
     errors.append(f'{language}: incompatible placeholders for {key!r}')
   except ValueError:
    errors.append(f'{language}: invalid format string for {key!r}')
 return errors
