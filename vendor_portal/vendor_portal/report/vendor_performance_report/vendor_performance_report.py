# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import cint, flt

from vendor_portal.overrides.purchase_receipt import DELIVERY_SCORE
from vendor_portal.overrides.purchase_receipt import RATING_TYPE as DELIVERY_TYPE


def execute(filters=None):
	filters = frappe._dict(filters or {})
	rating_types = _rating_types()
	columns = get_columns(rating_types)
	data = get_data(filters, rating_types)
	chart = get_chart(data)
	return columns, data, None, chart


def _rating_types():
	"""Rating types straight from the Vendor Rating Log meta -- single source of truth."""
	df = frappe.get_meta("Vendor Rating Log").get_field("rating_type")
	return [opt for opt in (df.options or "").split("\n") if opt]


def get_columns(rating_types):
	columns = [
		{"label": _("Supplier"), "fieldname": "supplier", "fieldtype": "Link", "options": "Supplier", "width": 170},
		{"label": _("Supplier Name"), "fieldname": "supplier_name", "fieldtype": "Data", "width": 180},
		{
			"label": _("Vendor Category"),
			"fieldname": "vendor_category",
			"fieldtype": "Link",
			"options": "Vendor Category",
			"width": 160,
		},
		{"label": _("Total POs"), "fieldname": "total_pos", "fieldtype": "Int", "width": 90},
		{"label": _("Total PO Value"), "fieldname": "total_po_value", "fieldtype": "Currency", "width": 130},
	]
	# One "Avg <Type> Score" column per rating type, generated from meta.
	for rt in rating_types:
		columns.append(
			{
				"label": _("Avg {0} Score").format(rt),
				"fieldname": f"avg_{frappe.scrub(rt)}_score",
				"fieldtype": "Float",
				"precision": 2,
				"width": 130,
			}
		)
	columns += [
		{"label": _("Overall Rating"), "fieldname": "overall_rating", "fieldtype": "Float", "precision": 2, "width": 120},
		{"label": _("Total Receipts"), "fieldname": "total_receipts", "fieldtype": "Int", "width": 110},
		{"label": _("On-Time Delivery %"), "fieldname": "on_time_pct", "fieldtype": "Percent", "width": 140},
		{"label": _("Short Delivery Count"), "fieldname": "short_delivery_count", "fieldtype": "Int", "width": 150},
	]
	return columns


def get_data(filters, rating_types):
	params = {}

	# Date range applied at each source table (each has its own date field).
	po_date = _date_condition("po.transaction_date", filters, params)
	pr_date = _date_condition("pr.posting_date", filters, params)
	rl_date = _date_condition("rl.rating_date", filters, params)

	# Conditional aggregation: one AVG(CASE ...) per rating type.
	score_selects = ",\n\t\t\t\t".join(
		"AVG(CASE WHEN rl.rating_type = {esc} THEN rl.score END) AS avg_{alias}_score".format(
			esc=frappe.db.escape(rt), alias=frappe.scrub(rt)
		)
		for rt in rating_types
	)
	main_score_cols = ",\n\t\t\t".join(
		"ROUND(rl.avg_{alias}_score, 2) AS avg_{alias}_score".format(alias=frappe.scrub(rt)) for rt in rating_types
	)

	# On-time / short bands derived from the delivery score matrix (no magic numbers).
	delivery_esc = frappe.db.escape(DELIVERY_TYPE)
	on_time_in = ", ".join(str(s) for s in sorted({s for (late, short), s in DELIVERY_SCORE.items() if not late})) or "NULL"
	short_in = ", ".join(str(s) for s in sorted({s for (late, short), s in DELIVERY_SCORE.items() if short})) or "NULL"

	# Supplier-level filters.
	conditions = ["s.disabled = 0"]
	if filters.get("supplier"):
		conditions.append("s.name = %(supplier)s")
		params["supplier"] = filters.supplier
	if filters.get("vendor_category"):
		conditions.append("s.vendor_category = %(vendor_category)s")
		params["vendor_category"] = filters.vendor_category
	if filters.get("min_rating"):
		conditions.append("(s.vendor_rating * 5) >= %(min_rating)s")
		params["min_rating"] = flt(filters.min_rating)
	where = " AND ".join(conditions)

	query = """
		SELECT
			s.name AS supplier,
			s.supplier_name,
			s.vendor_category,
			COALESCE(po.total_pos, 0) AS total_pos,
			COALESCE(po.total_po_value, 0) AS total_po_value,
			{main_score_cols},
			ROUND(s.vendor_rating * 5, 2) AS overall_rating,
			COALESCE(pr.total_receipts, 0) AS total_receipts,
			COALESCE(rl.delivery_count, 0) AS delivery_count,
			COALESCE(rl.on_time_count, 0) AS on_time_count,
			COALESCE(rl.short_delivery_count, 0) AS short_delivery_count
		FROM `tabSupplier` s
		LEFT JOIN (
			SELECT po.supplier,
				COUNT(DISTINCT po.name) AS total_pos,
				COALESCE(SUM(po.grand_total), 0) AS total_po_value
			FROM `tabPurchase Order` po
			WHERE po.docstatus = 1 {po_date}
			GROUP BY po.supplier
		) po ON po.supplier = s.name
		LEFT JOIN (
			SELECT pr.supplier, COUNT(pr.name) AS total_receipts
			FROM `tabPurchase Receipt` pr
			WHERE pr.docstatus = 1 {pr_date}
			GROUP BY pr.supplier
		) pr ON pr.supplier = s.name
		LEFT JOIN (
			SELECT rl.supplier,
				{score_selects},
				SUM(CASE WHEN rl.rating_type = {delivery_esc} THEN 1 ELSE 0 END) AS delivery_count,
				SUM(CASE WHEN rl.rating_type = {delivery_esc} AND rl.score IN ({on_time_in}) THEN 1 ELSE 0 END) AS on_time_count,
				SUM(CASE WHEN rl.rating_type = {delivery_esc} AND rl.score IN ({short_in}) THEN 1 ELSE 0 END) AS short_delivery_count
			FROM `tabVendor Rating Log` rl
			WHERE 1 = 1 {rl_date}
			GROUP BY rl.supplier
		) rl ON rl.supplier = s.name
		WHERE {where}
		ORDER BY overall_rating DESC, total_po_value DESC
	""".format(
		main_score_cols=main_score_cols,
		score_selects=score_selects,
		delivery_esc=delivery_esc,
		on_time_in=on_time_in,
		short_in=short_in,
		po_date=po_date,
		pr_date=pr_date,
		rl_date=rl_date,
		where=where,
	)

	rows = frappe.db.sql(query, params, as_dict=True)
	for r in rows:
		dc = cint(r.get("delivery_count"))
		r["on_time_pct"] = flt(r.get("on_time_count") / dc * 100, 2) if dc else 0.0
	return rows


def _date_condition(field, filters, params):
	"""Build an optional `AND field BETWEEN ...` fragment with unique param keys per table."""
	parts = []
	base = field.replace(".", "_")
	if filters.get("from_date"):
		parts.append(f"AND {field} >= %({base}_from)s")
		params[f"{base}_from"] = filters.from_date
	if filters.get("to_date"):
		parts.append(f"AND {field} <= %({base}_to)s")
		params[f"{base}_to"] = filters.to_date
	return " ".join(parts)


def get_chart(data):
	"""Bar chart: top 10 suppliers by overall rating (data already sorted desc)."""
	top = data[:10]
	return {
		"data": {
			"labels": [r.get("supplier_name") or r.get("supplier") for r in top],
			"datasets": [{"name": _("Overall Rating"), "values": [flt(r.get("overall_rating")) for r in top]}],
		},
		"type": "bar",
		"colors": ["#5e64ff"],
	}
