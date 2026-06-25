# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and Contributors
# See license.txt

# import frappe
from frappe.tests import IntegrationTestCase


# On IntegrationTestCase, the doctype test records and all
# link-field test record dependencies are recursively loaded
# Use these module variables to add/remove to/from that list
EXTRA_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]
# Don't auto-generate ERPNext-linked test records: walking into Supplier Group imports
# erpnext.tests.utils, which creates _Test fiscal years that clash with this site's real one.
IGNORE_TEST_RECORD_DEPENDENCIES = ["Supplier Group", "Role"]



class IntegrationTestVendorPortalSettings(IntegrationTestCase):
	"""
	Integration tests for VendorPortalSettings.
	Use this class for testing interactions between multiple components.
	"""

	pass
