# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt

"""Patch 2: recompute Supplier.vendor_rating + total_rating_count from the
actual Vendor Rating Log entries, using the canonical weighted formula.

It reuses update_supplier_rating() -- the SAME function the rating-log controller and the
daily scheduled job call -- so the weighted-average logic and the Vendor Portal Settings
weights live in exactly one place (no duplicated formula here).
"""

import frappe

from vendor_portal.vendor_portal.doctype.vendor_rating_log.vendor_rating_log import update_supplier_rating


def execute():
	suppliers = frappe.get_all("Supplier", pluck="name")
	for name in suppliers:
		# Recomputes the weighted rating from this supplier's rating logs (0 if none),
		# and refreshes total_rating_count.
		update_supplier_rating(name)

	frappe.db.commit()
	frappe.logger().info(f"recalculate_vendor_ratings: reprocessed {len(suppliers)} supplier(s).")
	print(f"[Patch 2] Recalculated vendor_rating + total_rating_count for {len(suppliers)} supplier(s).")
