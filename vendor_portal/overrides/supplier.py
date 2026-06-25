# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt

"""Supplier document events (Task 3.2), registered in hooks.py > doc_events.

Reacts to blacklist status changes WITHOUT overriding the Supplier controller class --
ERPNext keeps full ownership of Supplier; we only hook the on_update lifecycle event."""

import frappe
from frappe import _
from frappe.utils import cint

from vendor_portal.utils import notify_vendor_managers


def on_update(doc, method=None):
	"""Detect a flip of the blacklist flag and react: stamp an audit comment on the
	Supplier and alert the Vendor Managers. Uses Frappe's has_value_changed so we never
	hand-diff field values."""
	if not doc.has_value_changed("is_blacklisted"):
		return

	# On insert there is no prior state (has_value_changed is always True), so only react
	# to a brand-new Supplier if it was created already blacklisted -- not for normal creates.
	if doc.get_doc_before_save() is None and not cint(doc.is_blacklisted):
		return

	if cint(doc.is_blacklisted):
		reason = doc.blacklist_reason or _("No reason provided")
		doc.add_comment("Comment", text=_("Supplier blacklisted. Reason: {0}").format(reason))
		notify_vendor_managers(
			_("Supplier Blacklisted: {0}").format(doc.name),
			_("Supplier <b>{0}</b> has been blacklisted.<br>Reason: {1}").format(
				doc.supplier_name or doc.name, reason
			),
		)
	else:
		doc.add_comment("Comment", text=_("Supplier removed from blacklist."))
		notify_vendor_managers(
			_("Supplier Removed From Blacklist: {0}").format(doc.name),
			_("Supplier <b>{0}</b> has been removed from the blacklist.").format(
				doc.supplier_name or doc.name
			),
		)
