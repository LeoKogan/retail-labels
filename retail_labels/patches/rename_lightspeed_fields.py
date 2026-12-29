import frappe

# (DocType, old fieldname, new fieldname)
RENAMES = (
	("Retail Gift Certificate", "lightspeed_customer_code", "external_customer_code"),
	("Customer", "custom_lightspeed_id", "custom_external_id"),
	("Customer", "custom_lightspeed_customer_code", "custom_external_customer_code"),
)

MODULE = "retail_labels"


def execute():
	"""Rename the Lightspeed fieldnames to their External POS names.

	Runs before the DocTypes are synced, so stored values move to the new column
	before the sync would otherwise add the new column empty. Safe to run again:
	a field whose old column is gone is left alone.
	"""
	for doctype, old, new in RENAMES:
		rename_one(doctype, old, new)
	rename_provider_option()


def rename_one(doctype, old, new):
	if not frappe.db.table_exists(doctype):
		return

	if frappe.db.has_column(doctype, old):
		custom_old = frappe.db.get_value("Custom Field", {"dt": doctype, "fieldname": old}, "name")
		if custom_old and not frappe.db.exists("Custom Field", {"dt": doctype, "fieldname": new}):
			# Custom Field (the Customer fields): rename the field with its column.
			frappe.db.set_value("Custom Field", custom_old, "fieldname", new, update_modified=False)
			new_name = f"{doctype}-{new}"
			if custom_old == f"{doctype}-{old}" and not frappe.db.exists("Custom Field", new_name):
				frappe.rename_doc("Custom Field", custom_old, new_name, force=True)

		if not frappe.db.has_column(doctype, new):
			if not custom_old:
				frappe.reload_doc(MODULE, "doctype", frappe.scrub(doctype), force=True)
			if frappe.db.has_column(doctype, new) and not custom_old:
				from frappe.model.utils.rename_field import rename_field

				rename_field(doctype, old, new)
			else:
				frappe.db.rename_column(doctype, old, new)
		else:
			# Both columns exist, for example when the DocType was synced before this patch ran.
			frappe.db.sql(f"update `tab{doctype}` set `{new}` = `{old}`")
		frappe.clear_cache(doctype=doctype)

	update_references(doctype, old, new)


def update_references(doctype, old, new):
	for ps in frappe.get_all(
		"Property Setter", filters={"doc_type": doctype, "field_name": old}, fields=["name", "property"]
	):
		frappe.db.set_value("Property Setter", ps.name, "field_name", new, update_modified=False)
		new_name = f"{doctype}-{new}-{ps.property}"
		if ps.name == f"{doctype}-{old}-{ps.property}" and not frappe.db.exists("Property Setter", new_name):
			frappe.rename_doc("Property Setter", ps.name, new_name, force=True)

	frappe.db.set_value(
		"Custom Field", {"dt": doctype, "insert_after": old}, "insert_after", new, update_modified=False
	)
	for cf in frappe.get_all("Custom Field", filters={"fetch_from": ["like", f"%.{old}"]}, fields=["name", "fetch_from"]):
		link, _, source = (cf.fetch_from or "").partition(".")
		if source == old:
			frappe.db.set_value("Custom Field", cf.name, "fetch_from", f"{link}.{new}", update_modified=False)
	for df in frappe.get_all("DocField", filters={"fetch_from": ["like", f"%.{old}"]}, fields=["name", "fetch_from"]):
		link, _, source = (df.fetch_from or "").partition(".")
		if source == old:
			frappe.db.set_value("DocField", df.name, "fetch_from", f"{link}.{new}", update_modified=False)


def rename_provider_option():
	"""The Activation Provider option "Lightspeed" is now shown as "External POS"."""
	if frappe.db.table_exists("Retail Gift Certificate Type") and frappe.db.has_column(
		"Retail Gift Certificate Type", "provider"
	):
		frappe.db.sql(
			"update `tabRetail Gift Certificate Type` set provider = 'External POS' where provider = 'Lightspeed'"
		)
