# Copyright (c) 2026, Sanskar Technologies Pvt Ltd
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt, today


def execute(filters=None):
	filters = frappe._dict(filters or {})
	filters.setdefault("to_date", today())

	columns = get_columns()
	data = get_data(filters)
	chart = get_chart(data)
	return columns, data, None, chart


def get_columns():
	return [
		{"label": _("Vendor Category"), "fieldname": "vendor_category", "fieldtype": "Link", "options": "Vendor Category", "width": 180},
		{"label": _("Total Suppliers"), "fieldname": "total_suppliers", "fieldtype": "Int", "width": 130},
		{"label": _("Active Suppliers"), "fieldname": "active_suppliers", "fieldtype": "Int", "width": 130},
		{"label": _("Total PO Value"), "fieldname": "total_po_value", "fieldtype": "Currency", "width": 150},
		{"label": _("Avg PO Value"), "fieldname": "avg_po_value", "fieldtype": "Currency", "width": 140},
		{"label": _("Total Items Purchased"), "fieldname": "total_items", "fieldtype": "Float", "width": 150},
		{"label": _("Avg Vendor Rating"), "fieldname": "avg_rating", "fieldtype": "Float", "precision": 2, "width": 150},
		{"label": _("Lowest Rating Supplier"), "fieldname": "lowest_supplier", "fieldtype": "Link", "options": "Supplier", "width": 180},
	]


def get_data(filters):
	params = {}

	# Date range -> applies to the PO-derived metrics only (value / items).
	po_date = ""
	if filters.get("from_date"):
		po_date += " AND po.transaction_date >= %(from_date)s"
		params["from_date"] = filters.from_date
	if filters.get("to_date"):
		po_date += " AND po.transaction_date <= %(to_date)s"
		params["to_date"] = filters.to_date

	# Vendor Category filter -> restrict on the Supplier side of every subquery.
	cat_sup = ""
	cat_join = ""
	if filters.get("vendor_category"):
		cat_sup = " WHERE vendor_category = %(vendor_category)s"
		cat_join = " AND s.vendor_category = %(vendor_category)s"
		params["vendor_category"] = filters.vendor_category

	query = """
		SELECT
			sup.cat AS vendor_category,
			sup.total_suppliers,
			sup.active_suppliers,
			COALESCE(po.total_po_value, 0) AS total_po_value,
			COALESCE(po.avg_po_value, 0) AS avg_po_value,
			COALESCE(itm.total_items, 0) AS total_items,
			sup.avg_rating,
			sup.lowest_supplier
		FROM (
			SELECT
				COALESCE(vendor_category, 'Uncategorized') AS cat,
				COUNT(name) AS total_suppliers,
				SUM(CASE WHEN disabled = 0 THEN 1 ELSE 0 END) AS active_suppliers,
				ROUND(AVG(CASE WHEN total_rating_count > 0 THEN vendor_rating * 5 END), 2) AS avg_rating,
				SUBSTRING_INDEX(
					GROUP_CONCAT(
						CASE WHEN total_rating_count > 0 THEN name END
						ORDER BY vendor_rating ASC
					), ',', 1
				) AS lowest_supplier
			FROM `tabSupplier`
			{cat_sup}
			GROUP BY COALESCE(vendor_category, 'Uncategorized')
		) sup
		LEFT JOIN (
			SELECT COALESCE(s.vendor_category, 'Uncategorized') AS cat,
				SUM(po.grand_total) AS total_po_value,
				AVG(po.grand_total) AS avg_po_value
			FROM `tabPurchase Order` po
			JOIN `tabSupplier` s ON s.name = po.supplier
			WHERE po.docstatus = 1 {po_date} {cat_join}
			GROUP BY COALESCE(s.vendor_category, 'Uncategorized')
		) po ON po.cat = sup.cat
		LEFT JOIN (
			SELECT COALESCE(s.vendor_category, 'Uncategorized') AS cat,
				SUM(poi.qty) AS total_items
			FROM `tabPurchase Order Item` poi
			JOIN `tabPurchase Order` po ON po.name = poi.parent AND po.docstatus = 1
			JOIN `tabSupplier` s ON s.name = po.supplier
			WHERE 1 = 1 {po_date} {cat_join}
			GROUP BY COALESCE(s.vendor_category, 'Uncategorized')
		) itm ON itm.cat = sup.cat
		ORDER BY total_po_value DESC
	""".format(cat_sup=cat_sup, po_date=po_date, cat_join=cat_join)

	return frappe.db.sql(query, params, as_dict=True)


def get_chart(data):
	"""Pie chart: PO value distribution by vendor category."""
	if not data:
		return None
	return {
		"data": {
			"labels": [d.get("vendor_category") for d in data],
			"datasets": [{"name": _("PO Value"), "values": [flt(d.get("total_po_value")) for d in data]}],
		},
		"type": "pie",
	}
