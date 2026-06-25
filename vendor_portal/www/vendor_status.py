# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors

import frappe


def get_context(context):
	"""Public application-status page (data is fetched client-side via the guest API)."""
	context.no_cache = 1
