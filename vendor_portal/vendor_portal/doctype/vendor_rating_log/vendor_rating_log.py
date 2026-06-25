# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, today

from vendor_portal.utils import setting

# Vendor Rating Log type -> the Vendor Portal Settings weight field for that type.
# Extend here if a new rating type / weight is added (no other code changes needed).
TYPE_WEIGHT_FIELD = {
	"Delivery": "rating_weight_delivery",
	"Quality": "rating_weight_quality",
	"Pricing": "rating_weight_pricing",
	"Communication": "rating_weight_communication",
}


class VendorRatingLog(Document):
	def validate(self):
		# Float has no native min/max -- enforce the 1..5 rating range here
		if self.score is None or self.score < 1 or self.score > 5:
			frappe.throw(_("Score must be between 1 and 5."))

		# Guarantee the read-only audit fields are populated even if set via API
		if not self.rated_by:
			self.rated_by = frappe.session.user
		if not self.rating_date:
			self.rating_date = today()

	def on_update(self):
		# Fires after insert AND update -> keep the supplier's aggregate fresh.
		update_supplier_rating(self.supplier)

	def on_trash(self):
		# Runs before the row is removed, so exclude this log from the recompute.
		update_supplier_rating(self.supplier, exclude=self.name)


def update_supplier_rating(supplier, exclude=None):
	"""Recompute Supplier.vendor_rating + total_rating_count from its rating logs.

	vendor_rating is the weighted average of the per-type average scores, using the
	rating-type weights from Vendor Portal Settings (config-driven). It's stored as a
	0-1 fraction because the Supplier field is a Rating control (4.0/5 -> 0.8).
	"""
	if not supplier or not frappe.db.exists("Supplier", supplier):
		return

	filters = {"supplier": supplier}
	if exclude:
		filters["name"] = ["!=", exclude]
	logs = frappe.get_all("Vendor Rating Log", filters=filters, fields=["rating_type", "score"])

	if not logs:
		frappe.db.set_value(
			"Supplier", supplier, {"vendor_rating": 0, "total_rating_count": 0}, update_modified=False
		)
		return

	# average score per rating type
	scores_by_type = {}
	for log in logs:
		scores_by_type.setdefault(log.rating_type, []).append(flt(log.score))

	weighted_sum = 0.0
	weight_total = 0.0
	for rtype, scores in scores_by_type.items():
		type_avg = sum(scores) / len(scores)
		weight = flt(setting(TYPE_WEIGHT_FIELD[rtype])) if rtype in TYPE_WEIGHT_FIELD else 0.0
		weighted_sum += type_avg * weight
		weight_total += weight

	# normalise by the weights actually present; fall back to a plain average
	composite = (weighted_sum / weight_total) if weight_total else (sum(flt(l.score) for l in logs) / len(logs))

	frappe.db.set_value(
		"Supplier",
		supplier,
		{"vendor_rating": composite / 5.0, "total_rating_count": len(logs)},
		update_modified=False,
	)
