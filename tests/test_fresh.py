from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import fresh


class FreshTests(unittest.TestCase):
    def test_updated_module_is_read_again(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(fresh, "_seen", None), patch.object(sys, "dont_write_bytecode", True):
            root = Path(folder).resolve()
            file = root / "module_invente.py"
            file.write_text("A = 1\n")
            with patch.object(sys, "path", [str(root), *sys.path]):
                self.assertFalse(fresh.drop_old_modules(root))
                import module_invente
                self.assertFalse(fresh.drop_old_modules(root))
                self.assertIs(sys.modules["module_invente"], module_invente)
                file.write_text("A = 1\nNOUVEAU = 2\n")
                self.assertTrue(fresh.drop_old_modules(root))
                from module_invente import NOUVEAU
                self.assertEqual(NOUVEAU, 2)
                self.assertIn("unittest", sys.modules)
            sys.modules.pop("module_invente", None)


if __name__ == "__main__":
    unittest.main()
