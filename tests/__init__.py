"""The tests never touch the user's data: everything happens in a temporary folder."""
import atexit
import os
import tempfile

_folder = tempfile.TemporaryDirectory(prefix='academic-research-tests-')
atexit.register(_folder.cleanup)
os.environ['ACADEMIC_RESEARCH_HOME'] = _folder.name
os.environ['ACADEMIC_RESEARCH_LANG'] = 'en'
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
