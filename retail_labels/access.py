"""Who may use the label page and its API: store staff, and the Desk roles that handle stock."""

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


def can_print_labels():
	user = frappe.session.user
	return user == "Administrator" or (user != "Guest" and bool(LABEL_ROLES.intersection(frappe.get_roles(user))))


def check_label_access():
	"""Call this first in every label page and API method, outside any try block."""
	if not can_print_labels():
		raise frappe.PermissionError(_("Labels are only available to staff."))
