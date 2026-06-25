# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt

"""Shared helpers for the Vendor Portal app.

All tunable behaviour lives in the **Vendor Portal Settings** single DocType, so
the controllers stay free of hardcoded thresholds/roles. Access it through the
cached accessor below (uses Frappe's standard document cache)."""

import frappe

SETTINGS_DOCTYPE = "Vendor Portal Settings"


def get_settings():
	"""Return the cached Vendor Portal Settings single document."""
	return frappe.get_cached_doc(SETTINGS_DOCTYPE)


def setting(fieldname):
	"""Return a Vendor Portal Settings value, falling back to the field's declared
	default from the DocType meta when the stored value is blank. This keeps the
	default defined in ONE place (the DocType) -- never hardcoded in the controllers."""
	value = get_settings().get(fieldname)
	if value in (None, ""):
		df = frappe.get_meta(SETTINGS_DOCTYPE).get_field(fieldname)
		value = df.default if df else None
	return value


def default_country():
	"""Country configured during ERPNext setup -- avoids hardcoding a country."""
	return frappe.db.get_default("country") or frappe.defaults.get_global_default("country")


def vendor_manager_recipients():
	"""Enabled users holding the Vendor Manager role (excludes Administrator/Guest).
	Single source of truth for who receives Vendor Portal notifications -- used by both
	the scheduled jobs and the Supplier blacklist event."""
	from vendor_portal.permissions import VENDOR_MANAGER

	users = frappe.get_all("Has Role", {"role": VENDOR_MANAGER, "parenttype": "User"}, pluck="parent")
	return [
		u
		for u in set(users)
		if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled")
	]


def notify_vendor_managers(subject, message):
	"""Email all Vendor Managers. A missing outgoing email account is logged, never
	raised, so scheduled jobs and document events keep working without one configured."""
	recipients = vendor_manager_recipients()
	if not recipients:
		return
	try:
		frappe.sendmail(recipients=recipients, subject=subject, message=message)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "Vendor Portal notification email failed")
