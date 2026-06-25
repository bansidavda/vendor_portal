# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt


import frappe

VENDOR_MANAGER = "Vendor Manager"
PURCHASE_TEAM = "Purchase Team"
# Roles that bypass the row-level restrictions below.
PRIVILEGED_ROLES = {VENDOR_MANAGER, "System Manager", "Administrator"}


def _is_privileged(user):
	return bool(PRIVILEGED_ROLES & set(frappe.get_roles(user)))


def vendor_rating_log_has_permission(doc, ptype="read", user=None):
	"""A user may only edit/delete their OWN rating logs; Vendor Managers edit all.
	read/create/etc. are left to the DocType permissions."""
	user = user or frappe.session.user
	if ptype in ("write", "delete", "cancel", "submit"):
		if _is_privileged(user):
			return True
		return (doc.get("rated_by") == user) or (doc.get("owner") == user)
	return True


def vendor_onboarding_query_conditions(user=None):
	"""List filtering: Purchase Team sees only its own submissions; Vendor Managers see all."""
	user = user or frappe.session.user
	if _is_privileged(user):
		return ""
	return f"`tabVendor Onboarding`.`owner` = {frappe.db.escape(user)}"


def vendor_onboarding_has_permission(doc, ptype="read", user=None):
	"""Row-level access mirroring the list filter: Purchase Team may only access its OWN
	onboarding records; Vendor Managers (and privileged roles) access all."""
	user = user or frappe.session.user
	if _is_privileged(user):
		return True
	return doc.get("owner") == user


def vendor_rating_log_query_conditions(user=None):
	"""List filtering for Vendor Rating Log: non-privileged users see only logs they
	created or rated; Vendor Managers see all. (Server-side feature reads use
	frappe.get_all, which bypasses these conditions, so dashboards keep working.)"""
	user = user or frappe.session.user
	if _is_privileged(user):
		return ""
	escaped = frappe.db.escape(user)
	return f"(`tabVendor Rating Log`.`owner` = {escaped} OR `tabVendor Rating Log`.`rated_by` = {escaped})"
