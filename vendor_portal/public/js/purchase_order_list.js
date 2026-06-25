// Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
// Purchase Order list view (Tasks 2.1 A + 2.2 A). Loaded via doctype_list_js.
//
// NOTE: this is intentionally in doctype_list_js (not app_include_js). ERPNext's
// own purchase_order_list.js loads on the list page; app_include_js runs BEFORE it
// and would be overwritten. doctype_list_js loads AFTER ERPNext's, so our overrides
// reliably win. We EXTEND ERPNext's settings (keep its bulk-action onload).
(() => {
	const s = frappe.listview_settings["Purchase Order"] || (frappe.listview_settings["Purchase Order"] = {});

	// 2.1 A: make sure the required columns/data are loaded (+ schedule_date for "overdue").
	s.add_fields = Array.from(
		new Set([...(s.add_fields || []), "supplier", "supplier_name", "grand_total", "per_received", "status", "schedule_date"])
	);

	// 2.2 A: custom indicators -> Green = Completed, Orange = To Receive, Red = Overdue.
	s.get_indicator = function (doc) {
		const received = flt(doc.per_received);
		const overdue =
			doc.docstatus === 1 &&
			received < 100 &&
			doc.schedule_date &&
			frappe.datetime.get_diff(frappe.datetime.nowdate(), doc.schedule_date) > 0;

		if (doc.status === "Completed") {
			return [__("Completed"), "green", "status,=,Completed"];
		}
		if (overdue) {
			return [__("Overdue"), "red", "per_received,<,100|status,!=,Completed"];
		}
		if (doc.docstatus === 1 && received < 100) {
			return [__("To Receive"), "orange", "per_received,<,100"];
		}
		return [__(doc.status), "gray", "status,=," + doc.status];
	};

	//A: per-row "Quick Rate" action (Frappe's list views have no native)
	s.button = {
		show: (doc) => !!doc.supplier,
		get_label: () => __("Quick Rate"),
		get_description: (doc) => __("Quick Rate Supplier: {0}", [doc.supplier_name || doc.supplier]),
		action: (doc) => window.vendor_portal_rate_supplier(doc.supplier, { purchase_order: doc.name }),
	};
})();
