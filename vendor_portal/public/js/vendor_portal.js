// Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
// Global desk script (Task 2.2). Loaded via app_include_js in hooks.py.

// Shared "rate a supplier" dialog -- used by the Purchase Order list "Quick Rate"
// row action (Task 2.2 A). Exposed on window so the list script can call it.
window.vendor_portal_rate_supplier = function (supplier, extra) {
	extra = extra || {};
	frappe.xcall("vendor_portal.api.get_rating_types").then((types) => {
		const dialog = new frappe.ui.Dialog({
			title: __("Quick Rate Supplier: {0}", [supplier]),
			fields: [
				{
					fieldtype: "Select",
					fieldname: "rating_type",
					label: __("Rating Type"),
					options: (types || []).join("\n"),
					reqd: 1,
				},
				{ fieldtype: "Rating", fieldname: "score", label: __("Score (1-5)"), reqd: 1 },
				{ fieldtype: "Small Text", fieldname: "remarks", label: __("Remarks") },
			],
			primary_action_label: __("Submit Rating"),
			primary_action(values) {
				frappe
					.xcall(
						"vendor_portal.api.add_rating_log",
						Object.assign(
							{
								supplier: supplier,
								rating_type: values.rating_type,
								score: flt(values.score) * 5, // Rating control gives a 0-1 fraction
								remarks: values.remarks,
							},
							extra
						)
					)
					.then((name) => {
						frappe.show_alert({ message: __("Rating {0} created", [name]), indicator: "green" });
						dialog.hide();
					});
			},
		});
		dialog.show();
	});
};

// Task 2.2 B: override Purchase Invoice's refresh to warn on a low-rated supplier.
// frappe.ui.form.on is additive -- this runs alongside ERPNext's own PI script.
frappe.ui.form.on("Purchase Invoice", {
	refresh(frm) {
		if (!frm.doc.supplier) return;
		frappe.db.get_value("Supplier", frm.doc.supplier, ["vendor_rating", "total_rating_count"]).then((r) => {
			const s = r.message || {};
			const rating5 = flt(s.vendor_rating) * 5;
			// only warn for suppliers that actually have ratings and are below 3/5
			if (cint(s.total_rating_count) && rating5 < 3) {
				frm.dashboard.add_comment(
					__(
						"Note: This supplier has a low vendor rating ({0}/5). Consider reviewing vendor performance.",
						[rating5.toFixed(1)]
					),
					"orange",
					true
				);
			}
		});
	},
});
