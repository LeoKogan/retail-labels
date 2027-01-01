"""Offline tests: consignors may list and print only their own products.

Run from the repository folder:
python3 -m unittest retail_labels.tests.test_consignor_labels
"""

import importlib
import json
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
	sys.path.insert(0, str(ROOT))
try:
	from . import ensure_app_on_path
except ImportError:
	from retail_labels.tests import ensure_app_on_path


class AttrDict(dict):
	def __getattr__(self, name):
		try:
			return self[name]
		except KeyError as exc:
			raise AttributeError(name) from exc

	def __setattr__(self, name, value):
		self[name] = value


class FakeDB:
	def __init__(self, store):
		self.store = store

	def exists(self, doctype, name=None):
		if doctype == "DocType":
			return name in self.store.doctypes
		if isinstance(name, dict):
			return bool(self._match(doctype, name))
		return any(row.get("name") == name or row.get("item_code") == name for row in self.store.rows(doctype))

	def has_column(self, doctype, field):
		return field in self.store.columns.get(doctype, set())

	def get_value(self, doctype, filters, field=None, as_dict=False, order_by=None):
		if doctype == "Selling Settings":
			return "Standard Selling"
		rows = self._match(doctype, filters)
		if not rows:
			return None
		row = rows[0]
		if as_dict:
			if isinstance(field, (list, tuple)):
				return AttrDict({key: row.get(key) for key in field})
			return AttrDict(row)
		if isinstance(field, (list, tuple)):
			return [row.get(key) for key in field]
		if field:
			return row.get(field)
		return row.get("name")

	def get_single_value(self, doctype, field):
		return "Standard Selling" if field == "selling_price_list" else None

	def _match(self, doctype, filters):
		if isinstance(filters, str):
			filters = {"name": filters}
		out = []
		for row in self.store.rows(doctype):
			if all(row.get(key) == value for key, value in (filters or {}).items()):
				out.append(row)
		return out


class FakeStore:
	def __init__(self):
		self.doctypes = {
			"Store Consignor",
			"Consignor Product",
			"Item",
			"Item Barcode",
			"Item Price",
			"Retail Label Type",
		}
		self.columns = {
			"Item": {"product_id"},
			"Consignor Product": {"product_id"},
		}
		self.data = {
			"Store Consignor": [
				{"name": "a@example.com", "portal_user": "a@example.com", "owner": "a@example.com", "prefix": "AA"},
				{"name": "b@example.com", "portal_user": "b@example.com", "owner": "b@example.com", "prefix": "BB"},
			],
			"Consignor Product": [
				{
					"name": "AA-MUG",
					"email_id": "a@example.com",
					"item": "AA-MUG",
					"product_sku": "AA-MUG",
					"product_name": "A Mug",
					"product_sell_price": 18,
					"product_id": "pid-a",
				},
				{
					"name": "BB-BOWL",
					"email_id": "b@example.com",
					"item": "BB-BOWL",
					"product_sku": "BB-BOWL",
					"product_name": "B Bowl",
					"product_sell_price": 22,
					"product_id": "pid-b",
				},
			],
			"Item": [
				{"name": "AA-MUG", "item_code": "AA-MUG", "item_name": "A Mug", "disabled": 0, "standard_rate": 18, "product_id": "pid-a"},
				{"name": "BB-BOWL", "item_code": "BB-BOWL", "item_name": "B Bowl", "disabled": 0, "standard_rate": 22, "product_id": "pid-b"},
				{"name": "STORE-1", "item_code": "STORE-1", "item_name": "Store Item", "disabled": 0, "standard_rate": 9},
			],
			"Item Barcode": [
				{"name": "bc-a", "parent": "AA-MUG", "barcode": "111"},
				{"name": "bc-b", "parent": "BB-BOWL", "barcode": "222"},
			],
			"Item Price": [
				{"name": "p-a", "item_code": "AA-MUG", "price_list": "Standard Selling", "selling": 1, "price_list_rate": 18},
				{"name": "p-b", "item_code": "BB-BOWL", "price_list": "Standard Selling", "selling": 1, "price_list_rate": 22},
				{"name": "p-s", "item_code": "STORE-1", "price_list": "Standard Selling", "selling": 1, "price_list_rate": 9},
			],
			"Retail Label Type": [
				{
					"name": "DYMO",
					"label_type_name": "DYMO",
					"display_name": "Dymo",
					"sku_sample": "SAM-PLE-SKU",
					"product_name_sample": "Sample Product Name",
					"price_sample": 29.99,
					"label_width": 1,
					"label_height": 1,
					"labels_per_row": 1,
					"labels_per_column": 1,
					"page_width_inch": 1,
					"page_height_inch": 1,
					"label_orientation": "portrait",
				}
			],
		}

	def rows(self, doctype):
		return self.data.get(doctype, [])


def _match_filters(row, filters):
	if not filters:
		return True
	if isinstance(filters, list):
		for entry in filters:
			if len(entry) == 3:
				field, op, value = entry
			else:
				field, op, value = entry[0], "=", entry[1]
			current = row.get(field)
			if op == "=" and current != value:
				return False
			if op == "like" and str(value).strip("%").lower() not in str(current or "").lower():
				return False
			if op == "in" and current not in value and str(current or "").upper() not in {str(v).upper() for v in value}:
				return False
		return True
	for key, value in filters.items():
		current = row.get(key)
		if isinstance(value, (list, tuple)) and value and value[0] == "in":
			allowed = value[1]
			if current not in allowed and str(current or "").upper() not in {str(v).upper() for v in allowed}:
				return False
		elif isinstance(value, (list, tuple)) and value and value[0] == "like":
			if str(value[1]).strip("%").lower() not in str(current or "").lower():
				return False
		elif current != value:
			return False
	return True


class ConsignorLabelTest(unittest.TestCase):
	def setUp(self):
		ensure_app_on_path()
		self.store = FakeStore()
		f = types.ModuleType("frappe")
		f._ = lambda text: text
		f.PermissionError = PermissionError
		f.Redirect = type("Redirect", (Exception,), {})
		f.session = types.SimpleNamespace(user="a@example.com")
		f.local = types.SimpleNamespace(flags=types.SimpleNamespace())
		f.db = FakeDB(self.store)
		f.conf = types.SimpleNamespace(developer_mode=0)
		f.log_error = lambda *args, **kwargs: None
		f.get_traceback = lambda: ""
		f.whitelist = lambda *args, **kwargs: (lambda fn: fn)
		f.roles = {
			"a@example.com": ["Consignor", "All", "Guest"],
			"legacy@example.com": ["Consignor User", "All", "Guest"],
			"staff@example.com": ["Store Manager", "All", "Guest"],
			"Guest": ["Guest"],
		}
		f.get_roles = lambda user: self.frappe.roles.get(user, ["All", "Guest"])

		def get_all(doctype, filters=None, or_filters=None, fields=None, limit=None, limit_page_length=None, order_by=None, pluck=None):
			rows = []
			for row in self.store.rows(doctype):
				if not _match_filters(row, filters):
					continue
				if or_filters and not _match_or(row, or_filters):
					continue
				rows.append(AttrDict(row))
			cap = limit or limit_page_length
			if cap:
				rows = rows[: int(cap)]
			if pluck:
				return [row.get(pluck) for row in rows]
			return rows

		def _match_or(row, or_filters):
			if not or_filters:
				return True
			if isinstance(or_filters, dict):
				return any(_match_filters(row, {key: value}) for key, value in or_filters.items())
			return any(_match_filters(row, [entry]) for entry in or_filters)

		f.get_all = get_all
		self.frappe = f

		patcher = mock.patch.dict(sys.modules, {"frappe": f})
		patcher.start()
		self.addCleanup(patcher.stop)
		for name in (
			"retail_labels.access",
			"retail_labels.api.labels",
			"retail_labels.www.label_creator",
			"retail_labels.utils.label_generator",
		):
			sys.modules.pop(name, None)
			self.addCleanup(sys.modules.pop, name, None)

		self.access = importlib.import_module("retail_labels.access")
		self.labels = importlib.import_module("retail_labels.api.labels")
		self.page = importlib.import_module("retail_labels.www.label_creator")

	def as_user(self, user):
		self.frappe.session.user = user

	def test_user_maps_through_portal_user(self):
		self.assertEqual(self.access.get_store_consignor_for_user("a@example.com"), "a@example.com")
		self.store.data["Store Consignor"][0]["portal_user"] = None
		self.assertEqual(self.access.get_store_consignor_for_user("a@example.com"), "a@example.com")

	def test_consignor_lists_only_own_items(self):
		listed = self.labels.search_items(query="", limit=50)
		skus = {row["sku"] for row in listed["items"]}
		self.assertEqual(skus, {"AA-MUG"})
		found = self.labels.search_items(query="BOWL")
		self.assertEqual(found["items"], [])
		own = self.labels.search_items(query="MUG")
		self.assertEqual([row["sku"] for row in own["items"]], ["AA-MUG"])
		self.assertNotIn("cost", json.dumps(own))
		self.assertNotIn("supplier", json.dumps(own).lower())

	def test_consignor_loads_and_prints_own_item(self):
		loaded = self.labels.get_items_for_labels(item_codes="AA-MUG")
		self.assertTrue(loaded["success"])
		self.assertEqual(loaded["processed_content"][0]["sku"], "AA-MUG")
		self.assertEqual(loaded["processed_content"][0]["display_price"], "18.00")

		with mock.patch("retail_labels.utils.label_generator.create_labels_pdf", return_value="/tmp/labels.pdf"):
			# generate_labels imports create_labels_pdf inside the function
			printed = self.labels.generate_labels(
				"DYMO",
				json.dumps([{"sku": "AA-MUG", "product": "Hacked", "display_price": "1.00", "quantity": 2}]),
			)
		self.assertTrue(printed["success"])
		self.assertEqual(printed["filename"], "labels.pdf")

	def test_consignor_cannot_load_or_print_another_consignor_item(self):
		with self.assertRaises(PermissionError):
			self.labels.get_items_for_labels(item_codes="BB-BOWL")
		with self.assertRaises(PermissionError):
			self.labels.generate_labels(
				"DYMO",
				json.dumps([{"sku": "BB-BOWL", "product": "B Bowl", "display_price": "22.00", "quantity": 1}]),
			)
		with self.assertRaises(PermissionError):
			self.labels.preview_single_label("DYMO", "BB-BOWL", "B Bowl", "22.00")
		barcode = self.labels.search_items(query="222")
		self.assertEqual(barcode["items"], [])

	def test_legacy_consignor_user_is_scoped(self):
		self.store.data["Store Consignor"].append(
			{"name": "legacy@example.com", "portal_user": "legacy@example.com", "owner": "legacy@example.com"}
		)
		self.store.data["Consignor Product"].append(
			{
				"name": "LG-CUP",
				"email_id": "legacy@example.com",
				"item": "LG-CUP",
				"product_sku": "LG-CUP",
				"product_name": "Legacy Cup",
				"product_sell_price": 12,
			}
		)
		self.store.data["Item"].append(
			{"name": "LG-CUP", "item_code": "LG-CUP", "item_name": "Legacy Cup", "disabled": 0, "standard_rate": 12}
		)
		self.as_user("legacy@example.com")
		listed = self.labels.search_items(query="")
		self.assertEqual({row["sku"] for row in listed["items"]}, {"LG-CUP"})
		with self.assertRaises(PermissionError):
			self.labels.get_items_for_labels(item_codes="AA-MUG")

	def test_guest_is_redirected_to_login(self):
		self.as_user("Guest")
		context = AttrDict()
		with self.assertRaises(self.frappe.Redirect):
			self.page.get_context(context)
		self.assertEqual(self.frappe.local.flags.redirect_location, "/login?redirect-to=/label-creator")

	def test_staff_are_unchanged(self):
		self.as_user("staff@example.com")
		self.assertTrue(self.access.is_staff_label_user())
		self.assertFalse(self.access.is_consignor_label_user())
		found = self.labels.search_items(query="BOWL")
		self.assertEqual([row["sku"] for row in found["items"]], ["BB-BOWL"])
		store = self.labels.search_items(query="STORE")
		self.assertEqual([row["sku"] for row in store["items"]], ["STORE-1"])
		loaded = self.labels.get_items_for_labels(item_codes="BB-BOWL,STORE-1")
		self.assertTrue(loaded["success"])
		self.assertEqual({row["sku"] for row in loaded["processed_content"]}, {"BB-BOWL", "STORE-1"})
		csv_result = self.labels.upload_and_process(
			json.dumps([{"filename": "a.csv", "content": "product,sku,quantity,display_price\nMug,AA-MUG,1,18.00\n"}])
		)
		self.assertTrue(csv_result["success"])

	def test_consignor_cannot_upload_csv(self):
		with self.assertRaises(PermissionError):
			self.labels.upload_and_process(
				json.dumps([{"filename": "a.csv", "content": "product,sku,quantity,display_price\nMug,BB-BOWL,1,22.00\n"}])
			)

	def test_consignor_page_opens(self):
		context = AttrDict()
		self.page.get_context(context)
		self.assertTrue(context.is_consignor)
		self.assertFalse(context.show_sidebar)


if __name__ == "__main__":
	unittest.main()
