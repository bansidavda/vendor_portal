# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt

"""Tests for the Purchase Order / Purchase Receipt overrides, the rating recalculation,
the row-level permission rule, and the supplier comparison API (Task 3.5)."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import today

from vendor_portal import api
from vendor_portal.overrides import purchase_receipt as pr_hooks
from vendor_portal.permissions import vendor_rating_log_has_permission
from vendor_portal.utils import setting
from vendor_portal.vendor_portal.doctype.vendor_rating_log.vendor_rating_log import update_supplier_rating


def make_category(threshold=None):
	"""Create a Vendor Category (optionally with a minimum rating threshold)."""
	doc = frappe.get_doc({"doctype": "Vendor Category", "category_name": "Test Cat " + frappe.generate_hash(length=6)})
	if threshold is not None:
		doc.minimum_rating_threshold = threshold
	doc.insert(ignore_permissions=True)
	return doc.name


def make_user():
	"""Create a normal (non-privileged) user and return the email."""
	email = "user_" + frappe.generate_hash(length=6) + "@example.com"
	frappe.get_doc(
		{"doctype": "User", "email": email, "first_name": "Test", "send_welcome_email": 0, "roles": [{"role": "Purchase User"}]}
	).insert(ignore_permissions=True)
	return email


class TestVendorPortalAPI(IntegrationTestCase):
	def setUp(self):
		self.company = frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name")
		self.currency = frappe.db.get_value("Company", self.company, "default_currency")
		self.supplier_group = frappe.db.get_value("Supplier Group", {"is_group": 0}, "name")
		self.item = frappe.db.get_value(
			"Item", {"is_purchase_item": 1, "is_stock_item": 1, "has_variants": 0, "disabled": 0}, "name"
		)
		self.warehouse = frappe.db.get_value("Warehouse", {"company": self.company, "is_group": 0, "disabled": 0}, "name")

	def make_supplier(self, **kwargs):
		return frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": "Test Sup " + frappe.generate_hash(length=6),
				"supplier_group": self.supplier_group,
				"supplier_type": "Company",
				**kwargs,
			}
		).insert(ignore_permissions=True)

	def make_po(self, supplier, qty=10, rate=100, submit=False):
		po = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": supplier,
				"company": self.company,
				"transaction_date": today(),
				"schedule_date": today(),
				"currency": self.currency,
				"conversion_rate": 1,
				"items": [{"item_code": self.item, "qty": qty, "rate": rate, "schedule_date": today(), "warehouse": self.warehouse}],
			}
		)
		po.insert(ignore_permissions=True)
		if submit:
			po.submit()
		return po

	def add_rating(self, supplier, rating_type, score, **kwargs):
		return frappe.get_doc(
			{"doctype": "Vendor Rating Log", "supplier": supplier, "rating_type": rating_type, "score": score, **kwargs}
		).insert(ignore_permissions=True)

	def test_blacklisted_supplier_blocks_po(self):
		supplier = self.make_supplier(is_blacklisted=1, blacklist_reason="Fraudulent invoices")
		with self.assertRaises(frappe.ValidationError):
			self.make_po(supplier.name)

	def test_low_rating_blocks_po(self):
		category = make_category(threshold=3.0)
		supplier = self.make_supplier(vendor_category=category)
		# 0.4 fraction = 2.0 / 5, which is below the 3.0 threshold.
		frappe.db.set_value("Supplier", supplier.name, {"vendor_rating": 0.4, "total_rating_count": 3}, update_modified=False)
		with self.assertRaises(frappe.ValidationError):
			self.make_po(supplier.name)

	def test_po_submit_creates_pricing_rating(self):
		supplier = self.make_supplier()
		po = self.make_po(supplier.name, submit=True)
		logs = frappe.get_all("Vendor Rating Log", {"purchase_order": po.name, "rating_type": "Pricing"})
		self.assertEqual(len(logs), 1)

	def test_po_cancel_deletes_rating(self):
		supplier = self.make_supplier()
		po = self.make_po(supplier.name, submit=True)
		self.assertTrue(frappe.db.exists("Vendor Rating Log", {"purchase_order": po.name}))
		po.cancel()
		self.assertFalse(frappe.db.exists("Vendor Rating Log", {"purchase_order": po.name}))

	def test_pr_submit_creates_delivery_rating(self):
		from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt

		supplier = self.make_supplier()
		po = self.make_po(supplier.name, qty=10, rate=100, submit=True)

		pr = make_purchase_receipt(po.name)
		pr.posting_date = today()  # on time
		pr.insert(ignore_permissions=True)
		pr_hooks.on_submit(pr, "on_submit")  # run the delivery-rating logic

		logs = frappe.get_all("Vendor Rating Log", {"purchase_receipt": pr.name, "rating_type": "Delivery"}, ["score"])
		self.assertEqual(len(logs), 1)
		self.assertEqual(logs[0].score, 5)  # on time + full quantity = best score

	def test_vendor_rating_recalculation(self):
		supplier = self.make_supplier()
		for rating_type, score in [("Delivery", 4), ("Delivery", 2), ("Quality", 5), ("Pricing", 3)]:
			self.add_rating(supplier.name, rating_type, score)

		update_supplier_rating(supplier.name)

		# Per-type averages: Delivery = (4 + 2) / 2 = 3, Quality = 5, Pricing = 3.
		# Weighted average uses the weights from Vendor Portal Settings.
		wd = float(setting("rating_weight_delivery"))
		wq = float(setting("rating_weight_quality"))
		wp = float(setting("rating_weight_pricing"))
		composite = (3 * wd + 5 * wq + 3 * wp) / (wd + wq + wp)
		expected = composite / 5  # stored as a 0-1 fraction

		stored = float(frappe.db.get_value("Supplier", supplier.name, "vendor_rating"))
		self.assertAlmostEqual(stored, expected, places=4)
		self.assertEqual(frappe.db.get_value("Supplier", supplier.name, "total_rating_count"), 4)

	def test_permission_own_ratings_only(self):
		owner = make_user()
		other = make_user()
		supplier = self.make_supplier()
		log = self.add_rating(supplier.name, "Quality", 4, rated_by=owner)

		# The owner can edit their own rating; an unrelated user cannot.
		self.assertTrue(vendor_rating_log_has_permission(log, "write", owner))
		self.assertFalse(vendor_rating_log_has_permission(log, "write", other))

	def test_supplier_comparison_api(self):
		cheap = self.make_supplier()
		costly = self.make_supplier()
		self.make_po(costly.name, qty=5, rate=120, submit=True)
		self.make_po(cheap.name, qty=5, rate=80, submit=True)

		rows = api.get_supplier_comparison(self.item, qty=2)
		names = [r["supplier"] for r in rows]
		self.assertIn(cheap.name, names)
		self.assertIn(costly.name, names)

		# Rows are ordered by average rate (cheapest first) and include rating + cost.
		rates = [r["avg_rate"] for r in rows]
		self.assertEqual(rates, sorted(rates))
		for r in rows:
			self.assertIn("vendor_rating", r)
			self.assertIn("estimated_cost", r)
