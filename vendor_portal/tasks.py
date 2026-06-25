# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt

"""Scheduled background jobs (Task 3.1), registered in hooks.py > scheduler_events."""

import frappe
from frappe import _
from frappe.utils import add_days, add_to_date, cint, date_diff, flt, getdate, now_datetime, nowdate

from vendor_portal.overrides.purchase_receipt import (
	DELIVERY_SCORE,
	RATING_TYPE as DELIVERY_RATING_TYPE,
	_has_short_delivery,
	_is_late_delivery,
	_linked_po,
)
from vendor_portal.utils import (
	notify_vendor_managers as _email_vendor_managers,
	setting,
	vendor_manager_recipients as _vendor_manager_recipients,
)
from vendor_portal.vendor_portal.doctype.vendor_rating_log.vendor_rating_log import update_supplier_rating


# A) DAILY ratings
def auto_calculate_vendor_ratings():
	"""Recompute every active, categorised supplier's weighted rating; alert Vendor
	Managers when a supplier is below the configured low-rating threshold."""
	threshold = flt(setting("low_rating_threshold"))
	suppliers = frappe.get_all(
		"Supplier", filters={"disabled": 0, "vendor_category": ["is", "set"]}, pluck="name"
	)
	for name in suppliers:
		update_supplier_rating(name)  # weighted average from settings + total_rating_count
		rating, count = frappe.db.get_value("Supplier", name, ["vendor_rating", "total_rating_count"])
		rating5 = flt(rating) * 5
		if cint(count) and threshold and rating5 < threshold:
			_email_vendor_managers(
				_("Low Vendor Rating Alert: {0}").format(name),
				_(
					"Supplier <b>{0}</b> has a rating of {1}/5, below the threshold of {2}. "
					"Please review vendor performance."
				).format(name, round(rating5, 2), threshold),
			)
	frappe.db.commit()


# B) HOURLY deliveries
def auto_rate_deliveries():
	"""Safety net: rate any Purchase Receipt submitted in the last 2 hours that has no
	Delivery rating yet (e.g. created by a path that bypassed the on_submit hook)."""
	if not cint(setting("auto_rating_enabled")):
		return
	cutoff = add_to_date(now_datetime(), hours=-2)
	receipts = frappe.get_all(
		"Purchase Receipt", filters={"docstatus": 1, "modified": [">=", cutoff]}, pluck="name"
	)
	for pr_name in receipts:
		if frappe.db.exists(
			"Vendor Rating Log", {"purchase_receipt": pr_name, "rating_type": DELIVERY_RATING_TYPE}
		):
			continue
		doc = frappe.get_doc("Purchase Receipt", pr_name)
		is_short = _has_short_delivery(doc)
		is_late = _is_late_delivery(doc)
		frappe.get_doc(
			{
				"doctype": "Vendor Rating Log",
				"supplier": doc.supplier,
				"purchase_receipt": doc.name,
				"purchase_order": _linked_po(doc),
				"rating_type": DELIVERY_RATING_TYPE,
				"score": DELIVERY_SCORE[(is_late, is_short)],
				"remarks": _("Auto-rated by hourly job (late={0}, short_delivery={1}).").format(is_late, is_short),
			}
		).insert(ignore_permissions=True)
	frappe.db.commit()


# C) WEEKLY digest
def vendor_performance_digest():
	"""HTML performance summary emailed weekly to all Vendor Managers."""
	threshold = flt(setting("low_rating_threshold"))
	week_ago = add_days(nowdate(), -7)

	rated = {"total_rating_count": [">", 0]}
	top = frappe.get_all("Supplier", filters=rated, fields=["supplier_name", "vendor_rating"], order_by="vendor_rating desc", limit=5)
	bottom = frappe.get_all("Supplier", filters=rated, fields=["supplier_name", "vendor_rating"], order_by="vendor_rating asc", limit=5)
	below = [
		s
		for s in frappe.get_all("Supplier", filters=rated, fields=["supplier_name", "vendor_rating"])
		if flt(s.vendor_rating) * 5 < threshold
	]
	total_pos = frappe.db.count("Purchase Order", {"docstatus": 1, "transaction_date": [">=", week_ago]})
	new_onboardings = frappe.db.count("Vendor Onboarding", {"creation": [">=", week_ago]})

	def _rows(items):
		body = "".join(
			f"<tr><td>{frappe.utils.escape_html(i.supplier_name or '')}</td>"
			f"<td style='text-align:right'>{round(flt(i.vendor_rating) * 5, 2)} / 5</td></tr>"
			for i in items
		)
		return body or "<tr><td colspan='2' style='color:#888'>None</td></tr>"

	html = f"""
	<h3 style="color:#1a5276;">Weekly Vendor Performance Digest</h3>
	<p><b>This week:</b> {total_pos} Purchase Order(s) &nbsp;|&nbsp; {new_onboardings} new onboarding(s)</p>
	<h4>Top 5 Vendors</h4>
	<table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse;">{_rows(top)}</table>
	<h4>Bottom 5 Vendors</h4>
	<table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse;">{_rows(bottom)}</table>
	<h4 style="color:#c0392b;">Below Threshold ({threshold}/5): {len(below)}</h4>
	<table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse;">{_rows(below)}</table>
	"""
	_email_vendor_managers(_("Weekly Vendor Performance Digest"), html)
	return html


# D) CRON stale onboardings
def auto_expire_stale_onboardings():
	"""Onboardings stuck in Under Review: remind after 7 days, auto-reject after 14.
	(Days are measured from the record's last-modified time, used as the in-review proxy.)"""
	today = getdate(nowdate())
	pending = frappe.get_all(
		"Vendor Onboarding",
		filters={"onboarding_status": "Under Review", "docstatus": 1},
		fields=["name", "supplier_name", "modified", "email"],
	)
	for ob in pending:
		days = date_diff(today, getdate(ob.modified))
		if days > 14:
			doc = frappe.get_doc("Vendor Onboarding", ob.name)
			doc.db_set("onboarding_status", "Rejected")
			doc.db_set("rejection_reason", "Auto-rejected: Review period expired.")
			doc.db_set("reviewed_by", "Administrator")
			doc.db_set("review_date", now_datetime())
			_email_vendor_managers(
				_("Onboarding Auto-Rejected: {0}").format(ob.name),
				_("Vendor Onboarding {0} ({1}) was auto-rejected after {2} days in Under Review.").format(
					ob.name, ob.supplier_name, days
				),
			)
		elif days > 7:
			_email_vendor_managers(
				_("Onboarding Awaiting Review: {0}").format(ob.name),
				_("Vendor Onboarding {0} ({1}) has been Under Review for {2} days. Please review it.").format(
					ob.name, ob.supplier_name, days
				),
			)
	frappe.db.commit()
