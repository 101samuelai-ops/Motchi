import importlib.util
from pathlib import Path
import tempfile
import unittest
import zipfile

spec = importlib.util.spec_from_file_location("package_skill", Path(__file__).parents[1] / "package_skill.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ProductPackages(unittest.TestCase):
    def test_separate_reproducible_text_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            for product in ("motchi-companion", "motchi-hub"):
                a, b = Path(tmp) / (product + "-a.zip"), Path(tmp) / (product + "-b.zip")
                result = module.package(product, a)
                module.package(product, b)
                self.assertEqual(a.read_bytes(), b.read_bytes())
                self.assertEqual(result["runtimeRequired"], product == "motchi-hub")
                with zipfile.ZipFile(a) as z:
                    self.assertEqual(z.namelist(), [product + "/LICENSE.txt", product + "/SKILL.md"])
                    self.assertEqual(sum(n.endswith("SKILL.md") for n in z.namelist()), 1)
                    for name in z.namelist():
                        z.read(name).decode("utf-8")
                with self.assertRaises(ValueError):
                    module.package(product, a)

    def test_unknown_product_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                module.package("../private", Path(tmp) / "bad.zip")


if __name__ == "__main__":
    unittest.main()
