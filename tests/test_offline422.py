"""PowerShell captures stdout and passes it directly to ConvertFrom-Json."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import benchmark42
from tests.test_resolution42 import fixture


class OfflineCLI(unittest.TestCase):
    def test_stdout_is_one_json_document(self):
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(output), \
                patch.object(benchmark42, 'ROOT', Path(tmp)), \
                patch.object(benchmark42, 'load', return_value=fixture()), \
                patch.object(benchmark42, 'settings', return_value={}), \
                patch('sys.argv', ['benchmark42.py', '--offline']):
            benchmark42.main()
        status = json.loads(output.getvalue())
        self.assertEqual(status['checked'], 0)
        self.assertEqual(status['active'], '')
