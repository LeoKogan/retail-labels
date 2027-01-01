"""Who may use the label page and its API: store staff, and consignors for their own products."""

import frappe
from frappe import _

LABEL_ROLES = {
	"System Manager",
	"Label Creator User",
	# Store staff: the roles that Retail Store counts as staff (retail_store/staff.py).
	"Employee",
	"Employee Self Service",
	"Sales Associate",
	"Store Associate",
	"Store Manager",
	"Sales Store Manager",
	"Sales Manager",
	"Consignor Manager",
	"HR Manager",
	"HR User",
	# They print labels from items, purchase documents and stock entries in the Desk.
	"Item Manager",
	"Stock User",
	"Stock Manager",
	"Purchase User",
	"Purchase Manager",
}

# Portal roles. Legacy "Consignor User" is treated as Consignor.
CONSIGNOR_ROLES = {"Consignor", "Consignor User"}

# Staff roles from Retail Consignor Management. A user with any of these keeps
# full label access even if they also hold a consignor role.
CONSIGNOR_STAFF_ROLES = {
	"System Manager",
	"Consignor Manager",
	"Store Manager",
	"Sales Store Manager",
	"Sales Associate",
	"Store Associate",
}


def _roles(user=None):
	user = user or frappe.session.user
	if not user or user == "Guest":
		return set()
	return set(frappe.get_roles(user))


def is_staff_label_user(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or (user != "Guest" and bool(LABEL_ROLES.intersection(_roles(user))))


def is_consignor_label_user(user=None):
	"""True for a portal consignor who is not also staff."""
	user = user or frappe.session.user
	if not user or user in ("Guest", "Administrator"):
		return False
	if is_staff_label_user(user) or _roles(user).intersection(CONSIGNOR_STAFF_ROLES):
		return False
	return bool(_roles(user).intersection(CONSIGNOR_ROLES))


def can_print_labels(user=None):
	user = user or frappe.session.user
	return is_staff_label_user(user) or is_consignor_label_user(user)


def check_label_access():
	"""Call this first in every label page and API method, outside any try block."""
	if not can_print_labels():
		raise frappe.PermissionError(_("Labels are only available to staff and consignors."))


def check_staff_label_access():
	"""Desk Print Labels buttons stay staff-only."""
	if not is_staff_label_user():
		raise frappe.PermissionError(_("Labels are only available to staff."))


def get_store_consignor_for_user(user=None):
	"""Store Consignor linked to this login: portal_user first, then owner."""
	user = user or frappe.session.user
	if not user or user == "Guest":
		return None
	if not frappe.db.exists("DocType", "Store Consignor"):
		return None
	name = frappe.db.get_value("Store Consignor", {"portal_user": user}, "name")
	if name:
		return name
	return frappe.db.get_value("Store Consignor", {"owner": user}, "name")


def _norm(value):
	return (str(value).strip() if value is not None else "")


def _codes_for_product(row):
	codes = set()
	for value in (row.get("item"), row.get("product_sku"), row.get("name")):
		text = _norm(value)
		if text:
			codes.add(text)
			codes.add(text.upper())
	product_id = _norm(row.get("product_id"))
	if product_id and frappe.db.has_column("Item", "product_id"):
		item = frappe.db.get_value("Item", {"product_id": product_id}, "name")
		if item:
			codes.add(item)
			codes.add(item.upper())
	return codes


def consignor_owned_codes(consignor):
	"""Item codes and SKUs that belong to this Store Consignor."""
	if not consignor or not frappe.db.exists("DocType", "Consignor Product"):
		return set()
	fields = ["name", "item", "product_sku"]
	if frappe.db.has_column("Consignor Product", "product_id"):
		fields.append("product_id")
	rows = frappe.get_all(
		"Consignor Product",
		filters={"email_id": consignor},
		fields=fields,
		limit_page_length=0,
	)
	codes = set()
	for row in rows:
		codes.update(_codes_for_product(row))
	return codes


def _product_owner(code):
	"""Store Consignor that owns this Item / SKU, or None."""
	code = _norm(code)
	if not code or not frappe.db.exists("DocType", "Consignor Product"):
		return None
	for field in ("item", "product_sku", "name"):
		owner = frappe.db.get_value("Consignor Product", {field: code}, "email_id")
		if owner:
			return owner
		upper = code.upper()
		if upper != code:
			owner = frappe.db.get_value("Consignor Product", {field: upper}, "email_id")
			if owner:
				return owner
	if frappe.db.has_column("Item", "product_id") and frappe.db.has_column("Consignor Product", "product_id"):
		product_id = frappe.db.get_value("Item", code, "product_id")
		if product_id:
			owner = frappe.db.get_value("Consignor Product", {"product_id": product_id}, "email_id")
			if owner:
				return owner
	return None


def item_belongs_to_consignor(code, consignor):
	code = _norm(code)
	if not code or not consignor:
		return False
	owned = consignor_owned_codes(consignor)
	if code in owned or code.upper() in owned:
		return True
	return _product_owner(code) == consignor


def item_is_known(code):
	code = _norm(code)
	if not code:
		return False
	if frappe.db.exists("Item", code) or frappe.db.exists("Item", code.upper()):
		return True
	if frappe.db.exists("DocType", "Consignor Product"):
		for field in ("item", "product_sku", "name"):
			if frappe.db.exists("Consignor Product", {field: code}) or frappe.db.exists(
				"Consignor Product", {field: code.upper()}
			):
				return True
	return False


def assert_consignor_owns_item(code):
	"""Raise PermissionError when a consignor asks for someone else's item.

	Staff are unchanged. Unknown codes are left for the caller to treat as missing.
	"""
	if not is_consignor_label_user():
		return
	code = _norm(code)
	if not code:
		return
	consignor = get_store_consignor_for_user()
	if consignor and item_belongs_to_consignor(code, consignor):
		return
	if item_is_known(code) or not consignor:
		raise frappe.PermissionError(_("You can only use your own consignment products."))


def assert_consignor_owns_items(codes):
	for code in codes or []:
		assert_consignor_owns_item(code)


def consignor_label_row_from_product(code, quantity=1):
	"""Label row for a Consignor Product that has no ERP Item yet."""
	if not is_consignor_label_user():
		return None
	consignor = get_store_consignor_for_user()
	if not consignor or not frappe.db.exists("DocType", "Consignor Product"):
		return None
	code = _norm(code)
	product = None
	fields = ["name", "item", "product_sku", "product_name", "product_sell_price", "email_id"]
	for field in ("product_sku", "name", "item"):
		product = frappe.db.get_value(
			"Consignor Product",
			{field: code, "email_id": consignor},
			fields,
			as_dict=True,
		)
		if product:
			break
		if code.upper() != code:
			product = frappe.db.get_value(
				"Consignor Product",
				{field: code.upper(), "email_id": consignor},
				fields,
				as_dict=True,
			)
			if product:
				break
	if not product:
		return None
	sku = _norm(product.product_sku or product.item or product.name).upper()
	if not sku:
		return None
	try:
		qty = int(quantity or 1)
	except (TypeError, ValueError):
		qty = 1
	if qty < 1:
		qty = 1
	try:
		price = "{:.2f}".format(float(product.product_sell_price or 0))
	except (TypeError, ValueError):
		price = "0.00"
	return {
		"sku": sku,
		"product": _norm(product.product_name or sku),
		"display_price": price,
		"quantity": qty,
		"source": "consignor_product",
	}
