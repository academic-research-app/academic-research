"""Interface language. The source is in English; each file in locale/ translates it.

To add a language, copy locale/pt_BR.json, translate the values and add it to LANGUAGES.
"""
import json
import os

from . import settings

LANGUAGES = {'en': 'English', 'pt_BR': 'Português (Brasil)'}


def choose(environment=os.environ, preference=None):
    """The chosen language; otherwise the system's; otherwise English."""
    wanted = environment.get('ACADEMIC_RESEARCH_LANG') or (settings.get('language') if preference is None else preference)
    if wanted in LANGUAGES:
        return wanted
    system = next((environment[v] for v in ('LC_ALL', 'LC_MESSAGES', 'LANG') if environment.get(v)), '')
    return next((k for k in LANGUAGES if k.split('_')[0] == system.split('_')[0].split('.')[0]), 'en')


def catalog(language):
    file = settings.HERE/f'locale/{language}.json'
    return json.loads(file.read_text(encoding='utf-8')) if file.exists() else {}


LANGUAGE = choose()
_catalog = catalog(LANGUAGE)


def tr(text):
    return _catalog.get(text, text)


def number(n):
    return f'{n:,}'.replace(',', '.' if LANGUAGE == 'pt_BR' else ',')


def trn(one, many, n, **data):
    """Singular or plural, with the number already formatted."""
    return tr(one if n == 1 else many).format(n=number(n), **data)
