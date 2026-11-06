"""Release identity shared by the installed frontend and source checkout."""
from pathlib import Path
import tomllib

ROOT = Path(__file__).resolve().parent
REPOSITORY = 'https://github.com/italomlp/memory-rescue'

def version():
 installed = ROOT / 'VERSION'
 if installed.exists():
  return installed.read_text(encoding='utf-8').strip()
 with (ROOT.parent / 'Cargo.toml').open('rb') as stream:
  return tomllib.load(stream)['package']['version']
