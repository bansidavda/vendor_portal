# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt

"""Custom Purchase Order controller.

Registered through ``override_doctype_class`` in hooks.py, so ERPNext loads this
class in place of the stock :class:`PurchaseOrder`.

KEY PATTERN
-----------
Every overridden lifecycle method calls ``super().<method>()`` **first**, so all
of ERPNext's original behaviour runs unchanged; our code only *adds* to it.

All thresholds/toggles come from **Vendor Portal Settings** (no hardcoded magic
numbers), and the pricing band is computed, not hand-rolled per case.
"""

import frappe
from frappe import _
from frappe.query_builder.functions import Avg
from frappe.utils import cint, flt

from erpnext.buying.doctype.purchase_order.purchase_order import PurchaseOrder

from vendor_portal.utils import setting

RATING_TYPE = "Pricing"
# Pricing scores on the 1-5 scale: cheaper-than-average is best, costlier is worst.
SCORE_CHEAPER, SCORE_NEUTRAL, SCORE_COSTLIER = 5, 4, 3


class CustomPurchaseOrder(PurchaseOrder):
	def validate(self):
		super().validate()  # ERPNext validation first
		self._block_if_supplier_blacklisted()
		self._block_if_supplier_below_threshold()
		frappe.logger().info(f"PO {self.name} validated for supplier {self.supplier}")

	def on_submit(self):
		super().on_submit()
		self._auto_create_pricing_rating()

	def on_cancel(self):
		super().on_cancel()
		self._delete_linked_rating_logs()

	# validate helpers
	def _block_if_supplier_blacklisted(self):
		s = frappe.db.get_value(
			"Supplier", self.supplier, ["is_blacklisted", "blacklist_reason", "supplier_name"], as_dict=True
		)
		if s and s.is_blacklisted:
			frappe.throw(
				_("Cannot create Purchase Order for blacklisted supplier {0}. Reason: {1}").format(
					s.supplier_name, s.blacklist_reason or _("Not specified")
				)
			)

	def _block_if_supplier_below_threshold(self):
		s = frappe.db.get_value(
			"Supplier", self.supplier, ["vendor_rating", "vendor_category", "supplier_name", "total_rating_count"], as_dict=True
		)
		if not s or not s.vendor_category:
			return
		# Don't penalise as-yet-unrated suppliers.
		if not s.total_rating_count or not s.vendor_rating:
			return
		# Threshold is per category (Vendor Category.minimum_rating_threshold) -- not hardcoded.
		threshold = frappe.db.get_value("Vendor Category", s.vendor_category, "minimum_rating_threshold")
		if threshold is None:
			return
		# vendor_rating is a Rating field (0-1 fraction) -> express on the 1-5 scale.
		rating = round(flt(s.vendor_rating) * 5, 2)
		if rating < flt(threshold):
			frappe.throw(
				_("Supplier {0} rating ({1}) is below the minimum threshold ({2}) for {3}.").format(
					s.supplier_name, rating, threshold, s.vendor_category
				)
			)

	# submit/cancel helpers
	def _auto_create_pricing_rating(self):
		if not cint(setting("auto_rating_enabled")):
			return

		score = self._pricing_score(flt(setting("pricing_tolerance_percent")) / 100.0)
		frappe.get_doc(
			{
				"doctype": "Vendor Rating Log",
				"supplier": self.supplier,
				"purchase_order": self.name,
				"rating_type": RATING_TYPE,
				"score": score,
				"remarks": _("Auto-generated pricing rating on submission of Purchase Order {0}.").format(self.name),
			}
		).insert(ignore_permissions=True)
		frappe.logger().info(f"Auto-rating PO {self.name}: supplier {self.supplier} pricing score {score}")

	def _pricing_score(self, tolerance):
		"""Score this PO's total against the supplier's historical average."""
		avg = self._supplier_avg_po_value()
		if not avg:
			return SCORE_NEUTRAL  # no history -> neutral baseline
		if flt(self.grand_total) < avg * (1 - tolerance):
			return SCORE_CHEAPER
		if flt(self.grand_total) > avg * (1 + tolerance):
			return SCORE_COSTLIER
		return SCORE_NEUTRAL

	def _supplier_avg_po_value(self):
		po = frappe.qb.DocType("Purchase Order")
		result = (
			frappe.qb.from_(po)
			.select(Avg(po.grand_total))
			.where((po.supplier == self.supplier) & (po.docstatus == 1) & (po.name != self.name))
		).run()
		return flt(result[0][0]) if result and result[0][0] else 0

	def _delete_linked_rating_logs(self):
		for log in frappe.get_all("Vendor Rating Log", filters={"purchase_order": self.name}, pluck="name"):
			frappe.delete_doc("Vendor Rating Log", log, ignore_permissions=True)
