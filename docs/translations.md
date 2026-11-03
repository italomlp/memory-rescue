# Translating Memory Rescue

The interface uses JSON catalogs in `frontend/locales/`. English is the source catalog; `pt_BR.json` supplies Brazilian Portuguese. Keys identify English source messages. Values are translated strings or objects with `one` and `other` plural forms. Keep named placeholders such as `{count}` and `{path}` unchanged, but move them as natural for the language. Do not translate command names, application names, or machine-readable identifiers.

To add a language:

1. Copy `frontend/locales/en.json` to a JSON file named for the locale, and translate every value. Keep keys and placeholders unchanged. Translate both plural forms.
2. Register the locale in `frontend/i18n.py`: add it to `LANGUAGES`, `resolve_language`, and the list checked by `validate_catalogs`. Add its native name to the language selector and the catalogs. Include a system-locale mapping and English fallback.
3. Run `/usr/bin/python3 -m unittest discover -s tests -p 'test_i18n.py'` and add tests for locale selection and any plural rules needed by the new language. The current `one`/`other` rule supports English and Brazilian Portuguese; languages with additional plural categories require extending the translation layer and validation.
4. Run `./scripts/test-gtk.sh` and `./scripts/test-tray.sh` on an isolated bus and virtual display. Check long labels, warnings, recovery text and immediate switching. Build with `./scripts/build-deb.sh` and verify the installed catalog and interface using the isolated package checks described in [development](development.md).

A user preference lives in `$XDG_CONFIG_HOME/memory-rescue/settings.json`, or `~/.config/memory-rescue/settings.json` when XDG_CONFIG_HOME is unset. System is the default. Unknown external errors may still be displayed in their original language.
