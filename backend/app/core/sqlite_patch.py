# This file must be imported FIRST before any other imports
# It patches sqlite3 to use a newer SQLite version via pysqlite3 or a preloaded DLL
import sys
import os
import logging

logger = logging.getLogger(__name__)

# Preload a newer sqlite3.dll (e.g. placed in venv\Scripts) so that the
# _sqlite3 extension module binds to it instead of the stale system one.
try:
    import ctypes
    _venv_scripts = os.path.dirname(sys.executable)
    _candidate = os.path.join(_venv_scripts, "sqlite3.dll")
    if os.path.isfile(_candidate):
        ctypes.WinDLL(_candidate)
        logger.info(f"Preloaded newer sqlite3.dll from: {_candidate}")
except (OSError, ImportError):
    pass

try:
    __import__('pysqlite3')
    sys.modules['sqlite3'] = sys.modules.pop('pysqlite3')
    logger.info("sqlite3 patched to use pysqlite3")
except ImportError:
    logger.warning("pysqlite3 not available, using standard sqlite3")