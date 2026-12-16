"""Per-user GTK renderer preference, read before GTK is initialized."""
import os
from pathlib import Path
import tempfile

VALUES = ('auto', 'cairo')


def _path(environ=None):
    env = os.environ if environ is None else environ
    base = env.get('XDG_CONFIG_HOME', '')
    if not base or not os.path.isabs(base):
        base = os.path.join(env.get('HOME') or str(Path.home()), '.config')
    return Path(base) / 'memory-rescue' / 'renderer'


def load_renderer(environ=None):
    try:
        value = _path(environ).read_text(encoding='utf-8').strip()
    except (OSError, UnicodeError):
        return 'auto'
    return value if value in VALUES else 'auto'


def save_renderer(value, environ=None):
    if value not in VALUES:
        raise ValueError('Unsupported renderer preference')
    path = _path(environ)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
            temporary = stream.name
            stream.write(value + '\n')
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def apply_renderer(environ=None):
    """Apply cairo before GTK import; auto leaves the environment untouched."""
    env = os.environ if environ is None else environ
    if load_renderer(env) == 'cairo':
        env['GSK_RENDERER'] = 'cairo'
