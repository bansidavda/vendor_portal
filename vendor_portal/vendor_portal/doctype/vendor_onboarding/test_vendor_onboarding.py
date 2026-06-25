# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt

"""Tests for the Vendor Onboarding controller (Task 3.5)."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from vendor_portal.vendor_portal.doctype.vendor_onboarding.vendor_onboarding import (
	approve_onboarding,
	reject_onboarding,
)

# Skip auto-creating test records for these linked doctypes. Walking into ERPNext doctypes
# pulls in test fiscal years that clash with this site's real one; each test makes its own data.
IGNORE_TEST_RECORD_DEPENDENCIES = ["Supplier", "User", "Vendor Category"]

# A valid PAN: 5 letters, 4 digits, 1 letter.
VALID_PAN = "ABCDE1234F"


def make_category():
	"""Create a Vendor Category and return its name."""
	doc = frappe.get_doc({"doctype": "Vendor Category", "category_name": "Test Cat " + frappe.generate_hash(length=6)})
	doc.insert(ignore_permissions=True)
	return doc.name


class TestVendorOnboarding(IntegrationTestCase):
	def setUp(self):
		# approve_onboarding / reject_onboarding call frappe.db.commit(). Silence commit so each
		# test is rolled back at the end and nothing is left behind in the site.
		patch("frappe.db.commit").start()
		self.addCleanup(patch.stopall)
		self.category = make_category()

	def make_onboarding(self, gst, pan=VALID_PAN, n_docs=2):
		"""Build (not save) a Vendor Onboarding with the given GST/PAN and n_docs documents."""
		doc = frappe.get_doc(
			{
				"doctype": "Vendor Onboarding",
				"supplier_name": "Test Vendor " + frappe.generate_hash(length=6),
				"company_name": "Test Vendor Co",
				"email": "vendor@example.com",
				"phone": "9999999999",
				"vendor_category": self.category,
				"gst_number": gst,
				"pan_number": pan,
				"address_line_1": "1 Test Road",
				"city": "Ahmedabad",
				"state": "Gujarat",
			}
		)
		for _ in range(n_docs):
			doc.append("documents", {"document_type": "Other", "document_file": "/files/dummy.pdf"})
		return doc

	def test_gst_validation_format(self):
		doc = self.make_onboarding(gst="INVALIDGST")
		with self.assertRaises(frappe.ValidationError):
			doc.insert()

	def test_pan_validation_format(self):
		doc = self.make_onboarding(gst="24AAAAA0001A1Z5", pan="BADPAN")
		with self.assertRaises(frappe.ValidationError):
			doc.insert()

	def test_minimum_documents_required(self):
		doc = self.make_onboarding(gst="24AAAAA0002A1Z5", n_docs=0)
		doc.insert()  # draft is allowed
		with self.assertRaises(frappe.ValidationError):
			doc.submit()  # minimum-documents rule is checked on submit

	def test_approve_creates_supplier(self):
		doc = self.make_onboarding(gst="24AAAAA0003A1Z5")
		doc.insert()
		doc.submit()

		approve_onboarding(doc.name)
		doc.reload()

		self.assertEqual(doc.onboarding_status, "Approved")
		self.assertTrue(doc.linked_supplier)

		supplier = frappe.get_doc("Supplier", doc.linked_supplier)
		self.assertEqual(supplier.supplier_name, doc.supplier_name)
		self.assertEqual(supplier.vendor_category, self.category)
		self.assertEqual(supplier.onboarding_reference, doc.name)

	def test_reject_sets_reason(self):
		doc = self.make_onboarding(gst="24AAAAA0004A1Z5")
		doc.insert()
		doc.submit()

		reject_onboarding(doc.name, "Incomplete documentation")
		doc.reload()

		self.assertEqual(doc.onboarding_status, "Rejected")
		self.assertEqual(doc.rejection_reason, "Incomplete documentation")

	def test_duplicate_gst_blocked(self):
		gst = "24AAAAA0005A1Z5"
		first = self.make_onboarding(gst=gst)
		first.insert()
		first.submit()
		approve_onboarding(first.name)  # creates a Supplier carrying this GST

		second = self.make_onboarding(gst=gst)
		second.insert()  # draft is fine; the duplicate check runs on submit
		with self.assertRaises(frappe.ValidationError):
			second.submit()
