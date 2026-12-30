"""Offline tests of who may use the label page and its API. Run from the repository folder:
python3 -m unittest retail_labels.tests.test_access"""

import ast
import importlib
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1]
# These check the rights on the certificate itself, or are public on purpose.
OTHER_CHECKS = {"print_gift_certificate_pdf", "bulk_print_gift_certificates", "register_gift_certificate"}


class AccessTest(unittest.TestCase):
	def setUp(self):
		f = types.ModuleType("frappe")
		f._ = lambda text: text
		f.PermissionError = PermissionError
		f.session = types.SimpleNamespace(user="someone@example.com")
		patcher = mock.patch.dict(sys.modules, {"frappe": f})
		patcher.start()
		self.addCleanup(patcher.stop)
		sys.modules.pop("retail_labels.access", None)
		self.addCleanup(sys.modules.pop, "retail_labels.access", None)
		self.f, self.access = f, importlib.import_module("retail_labels.access")

	def allowed(self, *roles):
		self.f.get_roles = lambda user: [*roles, "All", "Guest"]
		return self.access.can_print_labels()

	def test_staff_only(self):
		for role in ("Employee", "Store Associate", "Consignor Manager", "Stock User"):
			self.assertTrue(self.allowed(role), role)
		for role in ("Consignor", "Customer", "Supplier"):
			self.assertFalse(self.allowed(role), role)
		with self.assertRaises(PermissionError):
			self.access.check_label_access()

	def test_every_api_method_checks_first(self):
		for path in (APP / "api").glob("*.py"):
			for node in ast.parse(path.read_text(encoding="utf-8")).body:
				if not isinstance(node, ast.FunctionDef) or node.name in OTHER_CHECKS:
					continue
				if any("whitelist" in ast.unparse(d) for d in node.decorator_list):
					first = node.body[1] if ast.get_docstring(node) else node.body[0]
					self.assertEqual(ast.unparse(first), "check_label_access()", node.name)


if __name__ == "__main__":
	unittest.main()
