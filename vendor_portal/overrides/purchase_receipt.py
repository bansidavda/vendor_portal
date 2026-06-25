# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import cint, date_diff, flt, getdate

from vendor_portal.utils import setting

RATING_TYPE = "Delivery"

# Declarative score matrix keyed by (is_late, is_short) -> 1-5 score.
DELIVERY_SCORE = {
	(False, False): 5,  # on-time and full
	(False, True): 4,  # on-time but short
	(True, False): 3,  # late but full
	(True, True): 2,  # late and short
}


def validate(doc, method=None):
	"""Flag short deliveries: any item whose accepted qty < threshold% of PO-ordered qty."""
	if _has_short_delivery(doc):
		doc.flags.has_short_delivery = True
		_add_short_delivery_comment(doc)


def on_submit(doc, method=None):
	"""Auto-create a Delivery Vendor Rating Log based on timeliness + completeness."""
	if not cint(setting("auto_rating_enabled")):
		return

	is_short = bool(doc.flags.get("has_short_delivery")) or _has_short_delivery(doc)
	is_late = _is_late_delivery(doc)
	score = DELIVERY_SCORE[(is_late, is_short)]

	frappe.get_doc(
		{
			"doctype": "Vendor Rating Log",
			"supplier": doc.supplier,
			"purchase_receipt": doc.name,
			"purchase_order": _linked_po(doc),
			"rating_type": RATING_TYPE,
			"score": score,
			"remarks": _(
				"Auto-generated delivery rating on submission of Purchase Receipt {0} (late={1}, short_delivery={2})."
			).format(doc.name, is_late, is_short),
		}
	).insert(ignore_permissions=True)
	frappe.logger().info(f"Auto-rating PR {doc.name}: supplier {doc.supplier} delivery score {score}")


# helpers
def _has_short_delivery(doc):
	# Threshold (% of ordered qty) is configurable in Vendor Portal Settings.
	threshold = flt(setting("short_delivery_threshold")) / 100.0
	for item in doc.items:
		po_item = item.get("purchase_order_item")
		if not po_item:
			continue  # not received against a PO -> nothing to compare
		ordered = flt(frappe.db.get_value("Purchase Order Item", po_item, "qty"))
		if not ordered:
			continue
		if flt(item.qty) < threshold * ordered:  # PR Item.qty = accepted quantity
			return True
	return False


def _linked_po(doc):
	for item in doc.items:
		if item.get("purchase_order"):
			return item.purchase_order
	return None


def _is_late_delivery(doc):
	po = _linked_po(doc)
	if not po:
		return False
	expected = frappe.db.get_value("Purchase Order", po, "schedule_date")
	if not expected:
		return False
	tolerance = cint(setting("late_delivery_tolerance_days"))
	return date_diff(getdate(doc.posting_date), getdate(expected)) > tolerance


def _add_short_delivery_comment(doc):
	# During the first insert the PR row isn't persisted yet, so a linked Comment
	# can't be created; validate() runs again on submit (row exists) and adds it.
	if not (doc.name and frappe.db.exists("Purchase Receipt", doc.name)):
		return
	already = frappe.db.exists(
		"Comment",
		{"reference_doctype": "Purchase Receipt", "reference_name": doc.name, "content": ["like", "%Short delivery detected%"]},
	)
	if not already:
		doc.add_comment(
			"Comment",
			text=_("Short delivery detected: one or more items were received below the configured threshold of the ordered quantity."),
		)
