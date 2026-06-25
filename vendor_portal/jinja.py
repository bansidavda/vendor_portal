# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt

"""Jinja helpers exposed to Print Formats / templates (Task 2.2 C).

Registered via the ``jinja`` hook in hooks.py."""

from frappe.utils import flt

FILLED_STAR = "★"  # ★
EMPTY_STAR = "☆"  # ☆


def rating_stars(value, out_of=5):
	"""Render a rating as star symbols, e.g. 3 -> ★★★☆☆.

	Accepts either a 1-5 score (3) or a 0-1 fraction as stored in a Rating field
	(0.6), so it works whether you pass Supplier.vendor_rating directly or a scaled
	value."""
	value = flt(value)
	if 0 < value <= 1:  # 0-1 fraction from a Rating field
		value = value * out_of
	filled = max(0, min(out_of, int(round(value))))
	return FILLED_STAR * filled + EMPTY_STAR * (out_of - filled)
