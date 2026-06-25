# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors

import frappe


def get_context(context):
	"""Public vendor-registration page. Exposes the vendor categories for the dropdown."""
	context.no_cache = 1
	context.categories = frappe.get_all("Vendor Category", pluck="name", order_by="name")
