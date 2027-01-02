import frappe

from retail_labels.access import check_label_access, is_consignor_label_user, is_staff_label_user


def get_context(context):
    """Context for label creator web page"""
    context.no_cache = 1

    if frappe.session.user == "Guest":
        frappe.local.flags.redirect_location = "/login?redirect-to=/label-creator"
        raise frappe.Redirect
    check_label_access()

    consignor = is_consignor_label_user()
    context.title = "Label Creator"
    context.is_consignor = consignor
    context.is_staff = is_staff_label_user()
    if consignor:
        # Website consignors use the shared consignor portal menu when Retail Store is installed.
        context.show_sidebar = 0
        context.retail_menu_page = True
    else:
        context.show_sidebar = 1
        context.website_sidebar = "Employee Side Bar"

    return context
