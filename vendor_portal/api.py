# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.query_builder.functions import Avg, Count, Sum
from frappe.utils import flt, formatdate


# List a supplier's rating logs, newest first.
@frappe.whitelist()
def get_supplier_rating_logs(supplier):
	"""Return all Vendor Rating Log rows for a supplier (newest first)."""
	return frappe.get_all(
		"Vendor Rating Log",
		filters={"supplier": supplier},
		fields=["name", "rating_date", "rating_type", "score", "remarks"],
		order_by="rating_date desc, creation desc",
	)


# Create a rating log (used by the "Rate This Supplier" dialog).
@frappe.whitelist()
def add_rating_log(supplier, rating_type, score, remarks=None, purchase_order=None, purchase_receipt=None):
	"""Create a Vendor Rating Log (used by the 'Rate This Supplier' dialog)."""
	doc = frappe.get_doc(
		{
			"doctype": "Vendor Rating Log",
			"supplier": supplier,
			"rating_type": rating_type,
			"score": flt(score),
			"remarks": remarks,
			"purchase_order": purchase_order,
			"purchase_receipt": purchase_receipt,
		}
	).insert()
	return doc.name


# Supplier stat tiles: PO count/value, average rating, rating count.
@frappe.whitelist()
def get_supplier_stats(supplier):
	"""Dashboard stats for a supplier: PO count, PO value, avg rating, rating count."""
	po = frappe.qb.DocType("Purchase Order")
	po_row = (
		frappe.qb.from_(po)
		.select(Count(po.name), Sum(po.grand_total))
		.where((po.supplier == supplier) & (po.docstatus == 1))
	).run()[0]

	vrl = frappe.qb.DocType("Vendor Rating Log")
	rating_row = (
		frappe.qb.from_(vrl).select(Count(vrl.name), Avg(vrl.score)).where(vrl.supplier == supplier)
	).run()[0]

	return {
		"total_pos": po_row[0] or 0,
		"total_po_value": flt(po_row[1]),
		"total_ratings": rating_row[0] or 0,
		"avg_rating": flt(rating_row[1], 2),
	}


# Available rating types, read from the DocType meta (no hardcoded list).
@frappe.whitelist()
def get_rating_types():
	"""Return the Vendor Rating Log 'rating_type' options from meta (no hardcoded list)."""
	df = frappe.get_meta("Vendor Rating Log").get_field("rating_type")
	return [opt for opt in (df.options or "").split("\n") if opt] if df else []


#Task 2.3 API


# Full supplier dashboard: PO/PR/PI totals + rating breakdown + recent ratings.
@frappe.whitelist()
def get_vendor_dashboard(supplier):
	"""One-stop supplier dashboard. Uses raw SQL across Purchase Order, Purchase
	Receipt, Purchase Invoice and Vendor Rating Log (incl. a JOIN for recent ratings)."""
	args = {"supplier": supplier}

	po = frappe.db.sql(
		"""
		SELECT COUNT(name) AS total_pos,
		       COALESCE(SUM(grand_total), 0) AS total_po_value,
		       COALESCE(SUM(CASE WHEN per_received < 100 THEN 1 ELSE 0 END), 0) AS pending_receipts
		FROM `tabPurchase Order`
		WHERE supplier = %(supplier)s AND docstatus = 1
		""",
		args,
		as_dict=True,
	)[0]

	pr = frappe.db.sql(
		"""
		SELECT COUNT(name) AS total_receipts
		FROM `tabPurchase Receipt`
		WHERE supplier = %(supplier)s AND docstatus = 1
		""",
		args,
		as_dict=True,
	)[0]

	pi = frappe.db.sql(
		"""
		SELECT COALESCE(SUM(grand_total), 0) AS total_invoiced,
		       COALESCE(SUM(outstanding_amount), 0) AS outstanding_amount
		FROM `tabPurchase Invoice`
		WHERE supplier = %(supplier)s AND docstatus = 1
		""",
		args,
		as_dict=True,
	)[0]

	# rating average + breakdown by type
	breakdown_rows = frappe.db.sql(
		"""
		SELECT rating_type, AVG(score) AS avg_score, COUNT(name) AS cnt
		FROM `tabVendor Rating Log`
		WHERE supplier = %(supplier)s
		GROUP BY rating_type
		""",
		args,
		as_dict=True,
	)
	rating_breakdown = {r.rating_type: flt(r.avg_score, 2) for r in breakdown_rows}
	total_ratings = sum(r.cnt for r in breakdown_rows)
	avg_rating = (
		flt(sum(flt(r.avg_score) * r.cnt for r in breakdown_rows) / total_ratings, 2) if total_ratings else 0
	)

	# recent ratings -- JOIN Vendor Rating Log with its Purchase Order for the PO value
	recent_ratings = frappe.db.sql(
		"""
		SELECT vrl.rating_date, vrl.rating_type, vrl.score, vrl.remarks, vrl.purchase_order,
		       po.grand_total AS po_value
		FROM `tabVendor Rating Log` vrl
		LEFT JOIN `tabPurchase Order` po ON po.name = vrl.purchase_order
		WHERE vrl.supplier = %(supplier)s
		ORDER BY vrl.rating_date DESC, vrl.creation DESC
		LIMIT 10
		""",
		args,
		as_dict=True,
	)

	return {
		"total_pos": po.total_pos,
		"total_po_value": flt(po.total_po_value),
		"total_receipts": pr.total_receipts,
		"pending_receipts": po.pending_receipts,
		"avg_rating": avg_rating,
		"rating_breakdown": rating_breakdown,
		"recent_ratings": recent_ratings,
		"total_invoiced": flt(pi.total_invoiced),
		"outstanding_amount": flt(pi.outstanding_amount),
	}


# Create a rating and recompute the supplier's weighted vendor_rating.
@frappe.whitelist()
def submit_vendor_rating(supplier, rating_type, score, remarks=None, purchase_order=None, purchase_receipt=None):
	"""Create a Vendor Rating Log and recompute the supplier's weighted vendor_rating
	(weights from Vendor Portal Settings) + total_rating_count."""
	from vendor_portal.vendor_portal.doctype.vendor_rating_log.vendor_rating_log import update_supplier_rating

	log = frappe.get_doc(
		{
			"doctype": "Vendor Rating Log",
			"supplier": supplier,
			"rating_type": rating_type,
			"score": flt(score),
			"remarks": remarks,
			"purchase_order": purchase_order,
			"purchase_receipt": purchase_receipt,
		}
	).insert()

	update_supplier_rating(supplier)
	sup = frappe.db.get_value("Supplier", supplier, ["vendor_rating", "total_rating_count"], as_dict=True)
	return {
		"rating_log": log.name,
		"vendor_rating": flt(sup.vendor_rating),
		"vendor_rating_out_of_5": flt(flt(sup.vendor_rating) * 5, 2),
		"total_rating_count": sup.total_rating_count,
	}


# Compare suppliers of an item by rate, vendor rating and delivery score.
@frappe.whitelist()
def get_supplier_comparison(item_code, qty=1):
	"""Compare suppliers who have supplied an item: rates, rating, delivery score, qty.
	Helps the purchase team pick a vendor."""
	qty = flt(qty) or 1
	rows = frappe.db.sql(
		"""
		SELECT po.supplier, po.supplier_name,
		       SUM(poi.qty) AS total_supplied_qty,
		       AVG(poi.rate) AS avg_rate
		FROM `tabPurchase Order Item` poi
		INNER JOIN `tabPurchase Order` po ON po.name = poi.parent
		WHERE poi.item_code = %(item)s AND po.docstatus = 1
		GROUP BY po.supplier, po.supplier_name
		ORDER BY avg_rate ASC
		""",
		{"item": item_code},
		as_dict=True,
	)

	for r in rows:
		# most recent rate this supplier quoted for the item
		last = frappe.db.sql(
			"""
			SELECT poi.rate
			FROM `tabPurchase Order Item` poi
			INNER JOIN `tabPurchase Order` po ON po.name = poi.parent
			WHERE poi.item_code = %(item)s AND po.supplier = %(supplier)s AND po.docstatus = 1
			ORDER BY po.transaction_date DESC, po.creation DESC
			LIMIT 1
			""",
			{"item": item_code, "supplier": r.supplier},
			as_dict=True,
		)
		r["last_rate"] = flt(last[0].rate) if last else flt(r.avg_rate)
		r["avg_rate"] = flt(r.avg_rate, 2)
		r["total_supplied_qty"] = flt(r.total_supplied_qty)
		r["vendor_rating"] = flt(flt(frappe.db.get_value("Supplier", r.supplier, "vendor_rating")) * 5, 2)
		delivery = frappe.db.sql(
			"SELECT AVG(score) FROM `tabVendor Rating Log` WHERE supplier = %(s)s AND rating_type = 'Delivery'",
			{"s": r.supplier},
		)
		r["delivery_score"] = flt((delivery[0][0] if delivery else 0) or 0, 2)
		r["estimated_cost"] = flt(r["last_rate"] * qty, 2)

	return rows


# Onboarding counts by status + recent submissions.
@frappe.whitelist()
def get_onboarding_status_summary():
	"""Counts of Vendor Onboarding records by status + recent submissions, for a dashboard widget."""
	counts = frappe.db.sql(
		"""
		SELECT onboarding_status, COUNT(name) AS cnt
		FROM `tabVendor Onboarding`
		GROUP BY onboarding_status
		""",
		as_dict=True,
	)
	by_status = {r.onboarding_status: r.cnt for r in counts}

	recent_submissions = frappe.get_all(
		"Vendor Onboarding",
		fields=["name", "supplier_name", "onboarding_status", "vendor_category", "creation"],
		order_by="creation desc",
		limit=10,
	)

	return {
		"total_pending": by_status.get("Under Review", 0),
		"total_approved": by_status.get("Approved", 0),
		"total_rejected": by_status.get("Rejected", 0),
		"total_draft": by_status.get("Draft", 0),
		"recent_submissions": recent_submissions,
	}


# Dashboard page chart data
# Chart: vendor rating distribution (histogram).
@frappe.whitelist()
def dashboard_rating_distribution():
	"""Histogram: how many rated suppliers fall in each 1-point rating band (0-1 .. 4-5)."""
	bands = ["0-1", "1-2", "2-3", "3-4", "4-5"]
	counts = [0, 0, 0, 0, 0]
	for row in frappe.get_all("Supplier", filters={"total_rating_count": [">", 0]}, fields=["vendor_rating"]):
		rating5 = flt(row.vendor_rating) * 5
		counts[min(int(rating5), 4)] += 1  # 4.0-5.0 all fall in the last band
	return {"labels": bands, "datasets": [{"name": _("Suppliers"), "values": counts}]}


# Chart: onboarding pipeline (funnel).
@frappe.whitelist()
def dashboard_onboarding_pipeline():
	"""Funnel/pipeline: Vendor Onboarding count per status (statuses read from meta)."""
	options = frappe.get_meta("Vendor Onboarding").get_field("onboarding_status").options or ""
	statuses = [s for s in options.split("\n") if s]
	values = [frappe.db.count("Vendor Onboarding", {"onboarding_status": s}) for s in statuses]
	return {"labels": statuses, "datasets": [{"name": _("Onboardings"), "values": values}]}


# Chart: PO volume by vendor category (bar).
@frappe.whitelist()
def dashboard_po_by_category():
	"""Bar: total submitted Purchase Order value grouped by the supplier's vendor category."""
	rows = frappe.db.sql(
		"""
		SELECT COALESCE(s.vendor_category, 'Uncategorized') AS category,
		       COALESCE(SUM(po.grand_total), 0) AS total
		FROM `tabPurchase Order` po
		JOIN `tabSupplier` s ON s.name = po.supplier
		WHERE po.docstatus = 1
		GROUP BY COALESCE(s.vendor_category, 'Uncategorized')
		ORDER BY total DESC
		""",
		as_dict=True,
	)
	return {
		"labels": [r.category for r in rows],
		"datasets": [{"name": _("PO Value"), "values": [flt(r.total) for r in rows]}],
	}


# Chart: delivery performance trend (line).
@frappe.whitelist()
def dashboard_delivery_trend():
	"""Line: average Delivery rating score per month."""
	from vendor_portal.overrides.purchase_receipt import RATING_TYPE as DELIVERY_TYPE

	rows = frappe.db.sql(
		"""
		SELECT DATE_FORMAT(rating_date, '%%Y-%%m') AS month, AVG(score) AS avg_score
		FROM `tabVendor Rating Log`
		WHERE rating_type = %(t)s AND rating_date IS NOT NULL
		GROUP BY month
		ORDER BY month
		""",
		{"t": DELIVERY_TYPE},
		as_dict=True,
	)
	return {
		"labels": [r.month for r in rows],
		"datasets": [{"name": _("Avg Delivery Score"), "values": [flt(r.avg_score, 2) for r in rows]}],
	}


# Vendor self-service portal (guest-accessible; backs the /vendor-register and /vendor-status pages)
# The deliberate public-safe subset of Vendor Onboarding fields a vendor may submit themselves.
PUBLIC_ONBOARDING_FIELDS = [
	"supplier_name",
	"company_name",
	"email",
	"phone",
	"vendor_category",
	"gst_number",
	"pan_number",
	"address_line_1",
	"city",
	"state",
]


# Public: create a Vendor Onboarding application from the self-service web form.
@frappe.whitelist(allow_guest=True)
def register_vendor(**kwargs):
	"""Create a draft Vendor Onboarding from the public form. Guest has no create permission,
	so we insert with ignore_permissions -- the controller still validates GST/PAN/email."""
	data = {"doctype": "Vendor Onboarding"}
	for field in PUBLIC_ONBOARDING_FIELDS:
		if kwargs.get(field):
			data[field] = kwargs.get(field)

	doc = frappe.get_doc(data)
	doc.insert(ignore_permissions=True)
	frappe.db.commit()
	return {
		"name": doc.name,
		"message": _("Application received. Your reference ID is {0}.").format(doc.name),
	}


# Public: look up an application's status by reference ID + matching email.
@frappe.whitelist(allow_guest=True)
def get_public_onboarding_status(reference_id, email):
	"""Status check for vendors. Requires BOTH the reference ID and the email it was filed with,
	so applications can't be enumerated. Returns only public-safe fields."""
	if not (reference_id and email):
		return {"error": _("Please provide both the reference ID and your email.")}

	ob = frappe.db.get_value(
		"Vendor Onboarding",
		reference_id,
		["name", "supplier_name", "vendor_category", "onboarding_status", "rejection_reason", "creation", "email"],
		as_dict=True,
	)
	if not ob or (ob.email or "").strip().lower() != email.strip().lower():
		return {"error": _("No matching application found. Please check your reference ID and email.")}

	return {
		"name": ob.name,
		"supplier_name": ob.supplier_name,
		"vendor_category": ob.vendor_category,
		"status": ob.onboarding_status,
		"rejection_reason": ob.rejection_reason,
		"submitted_on": formatdate(ob.creation),
	}
