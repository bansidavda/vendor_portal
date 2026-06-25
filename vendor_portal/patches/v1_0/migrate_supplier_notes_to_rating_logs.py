# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt

"""Patch 3: turn free-text Supplier comments into structured Vendor Rating Log
entries with an estimated score -- "intelligent" data migration.

For every Supplier comment we:
  * strip the HTML and scan for sentiment keywords -> an estimated 1-5 score,
  * infer the rating_type (Delivery if the text is about delivery, else a quality default),
  * write a Vendor Rating Log tagged with the source comment id so the patch is idempotent
    (re-running it never creates duplicates).
Rating types are validated against the live meta, so nothing is hardcoded that the
Vendor Rating Log DocType doesn't actually declare.
"""

import frappe
from frappe.utils import strip_html

# Sentiment bands, checked in order: strongest signals first so "very good" beats "good".
KEYWORD_SCORES = [
	(5, ["excellent", "outstanding", "exceptional", "very good", "highly reliable"]),
	(1, ["terrible", "worst", "fraud", "unacceptable", "blacklist", "never again"]),
	(2, ["bad", "poor", "late delivery", "late", "delay", "delayed", "slow", "defective", "damaged", "rejected"]),
	(4, ["good", "reliable", "prompt", "on time", "on-time", "satisfactory", "quality"]),
	(3, ["average", "ok", "okay", "fair", "moderate", "acceptable"]),
]

DELIVERY_HINTS = ["deliver", "late", "delay", "ship", "dispatch", "logistic", "lead time"]


def execute():
	rating_types = _rating_types()
	if not rating_types:
		frappe.logger().info("migrate_supplier_notes_to_rating_logs: no rating types defined; skipping.")
		return

	default_type = "Quality" if "Quality" in rating_types else rating_types[0]
	delivery_type = "Delivery" if "Delivery" in rating_types else default_type

	comments = frappe.get_all(
		"Comment",
		filters={"reference_doctype": "Supplier", "comment_type": "Comment"},
		fields=["name", "reference_name", "content"],
	)

	created = 0
	skipped = 0
	for c in comments:
		if not c.reference_name or not frappe.db.exists("Supplier", c.reference_name):
			continue

		text = strip_html(c.content or "").lower()
		score = _estimate_score(text)
		if not score:
			continue  # no rating signal in this note

		# Idempotency: the source comment id is embedded in remarks; skip if already migrated.
		marker = f"[migrated:comment:{c.name}]"
		if frappe.db.exists("Vendor Rating Log", {"remarks": ["like", f"%{marker}%"]}):
			skipped += 1
			continue

		rating_type = delivery_type if any(h in text for h in DELIVERY_HINTS) else default_type
		frappe.get_doc(
			{
				"doctype": "Vendor Rating Log",
				"supplier": c.reference_name,
				"rating_type": rating_type,
				"score": score,
				"remarks": f"Estimated from supplier note (auto-migrated). {marker}",
			}
		).insert(ignore_permissions=True)
		created += 1

	frappe.db.commit()
	frappe.logger().info(
		f"migrate_supplier_notes_to_rating_logs: created {created}, skipped {skipped} (already migrated)."
	)
	print(f"[Patch 3] Created {created} rating log(s) from supplier notes; skipped {skipped} already migrated.")


def _rating_types():
	df = frappe.get_meta("Vendor Rating Log").get_field("rating_type")
	return [opt for opt in (df.options or "").split("\n") if opt]


def _estimate_score(text):
	"""Return an estimated 1-5 score from sentiment keywords, or None if no signal."""
	for score, keywords in KEYWORD_SCORES:
		if any(kw in text for kw in keywords):
			return score
	return None
