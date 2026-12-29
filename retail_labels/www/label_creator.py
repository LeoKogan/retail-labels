import frappe

from retail_labels.access import check_label_access


def get_context(context):
    """Context for label creator web page"""
    context.no_cache = 1

    if frappe.session.user == "Guest":
        frappe.local.flags.redirect_location = "/login?redirect-to=/label-creator"
        raise frappe.Redirect
    check_label_access()

    context.title = "Label Creator"
    context.show_sidebar = 1
    context.website_sidebar = "Employee Side Bar"

    return context
