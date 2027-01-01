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
ROOT = APP.parent
if str(ROOT) not in sys.path:
	sys.path.insert(0, str(ROOT))
try:
	from . import ensure_app_on_path
except ImportError:
	from retail_labels.tests import ensure_app_on_path
# These check the rights on the certificate itself, or are public on purpose.
OTHER_CHECKS = {"print_gift_certificate_pdf", "bulk_print_gift_certificates", "register_gift_certificate"}
STAFF_ONLY_API = {"get_label_rows_for_doc", "generate_from_items"}


class AccessTest(unittest.TestCase):
	def setUp(self):
		ensure_app_on_path()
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

	def test_staff_and_consignors(self):
		for role in ("Employee", "Store Associate", "Consignor Manager", "Stock User"):
			self.assertTrue(self.allowed(role), role)
			self.assertTrue(self.access.is_staff_label_user(), role)
		for role in ("Consignor", "Consignor User"):
			self.assertTrue(self.allowed(role), role)
			self.assertTrue(self.access.is_consignor_label_user(), role)
			self.assertFalse(self.access.is_staff_label_user(), role)
		for role in ("Customer", "Supplier"):
			self.assertFalse(self.allowed(role), role)
		self.f.session.user = "Guest"
		self.assertFalse(self.access.can_print_labels())
		self.f.session.user = "someone@example.com"
		self.f.get_roles = lambda user: ["Customer", "All", "Guest"]
		with self.assertRaises(PermissionError):
			self.access.check_label_access()
		self.f.get_roles = lambda user: ["Consignor", "All", "Guest"]
		self.access.check_label_access()
		with self.assertRaises(PermissionError):
			self.access.check_staff_label_access()

	def test_staff_keep_full_access_when_they_also_have_consignor_role(self):
		self.assertTrue(self.allowed("Store Manager", "Consignor"))
		self.assertTrue(self.access.is_staff_label_user())
		self.assertFalse(self.access.is_consignor_label_user())

	def test_every_api_method_checks_first(self):
		for path in (APP / "api").glob("*.py"):
			for node in ast.parse(path.read_text(encoding="utf-8")).body:
				if not isinstance(node, ast.FunctionDef) or node.name in OTHER_CHECKS:
					continue
				if any("whitelist" in ast.unparse(d) for d in node.decorator_list):
					first = node.body[1] if ast.get_docstring(node) else node.body[0]
					expected = (
						"check_staff_label_access()"
						if node.name in STAFF_ONLY_API
						else "check_label_access()"
					)
					self.assertEqual(ast.unparse(first), expected, node.name)


if __name__ == "__main__":
	unittest.main()
