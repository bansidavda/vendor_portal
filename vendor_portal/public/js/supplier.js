// Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
// Supplier client script (Task 2.1 B). Loaded via doctype_js in hooks.py.

frappe.ui.form.on("Supplier", {
	refresh(frm) {
		if (frm.is_new()) return;
		render_stats(frm);
		add_blacklist_button(frm);
		add_view_onboarding_button(frm);
		show_low_rating_indicator(frm);
	},
});

// Dashboard stats: Total POs, Total PO Value, Avg Rating, Total Ratings.
function render_stats(frm) {
	frappe.xcall("vendor_portal.api.get_supplier_stats", { supplier: frm.doc.name }).then((s) => {
		if (!s) return;
		frm.dashboard.add_indicator(__("Total POs: {0}", [s.total_pos]), "blue");
		frm.dashboard.add_indicator(__("Total PO Value: {0}", [format_currency(s.total_po_value)]), "blue");
		frm.dashboard.add_indicator(
			__("Avg Rating: {0} / 5", [s.avg_rating]),
			s.total_ratings ? "green" : "gray"
		);
		frm.dashboard.add_indicator(__("Total Ratings: {0}", [s.total_ratings]), "blue");
	});
}

// "Blacklist Supplier" -> prompt for reason -> set flag + save (Purchase Manager only).
function add_blacklist_button(frm) {
	// Task 2.1B: button visible to Purchase Manager only.
	// (Vendor Managers can still blacklist by editing the field directly -- they have write on Supplier.)
	if (cint(frm.doc.is_blacklisted) || !frappe.user.has_role("Purchase Manager")) return;
	frm.add_custom_button(__("Blacklist Supplier"), () => {
		frappe.prompt(
			{ fieldtype: "Small Text", fieldname: "reason", label: __("Reason for Blacklisting"), reqd: 1 },
			(values) => {
				frm.set_value("is_blacklisted", 1);
				frm.set_value("blacklist_reason", values.reason);
				frm.save();
			},
			__("Blacklist Supplier"),
			__("Confirm")
		);
	});
}

// "View Onboarding" -> open the linked Vendor Onboarding record.
function add_view_onboarding_button(frm) {
	if (!frm.doc.onboarding_reference) return;
	frm.add_custom_button(__("View Onboarding"), () => {
		frappe.set_route("Form", "Vendor Onboarding", frm.doc.onboarding_reference);
	});
}

// Orange banner when the rating is below the configured low-rating threshold.
function show_low_rating_indicator(frm) {
	if (!cint(frm.doc.total_rating_count)) return;
	frappe.db.get_single_value("Vendor Portal Settings", "low_rating_threshold").then((threshold) => {
		const rating5 = flt(frm.doc.vendor_rating) * 5;
		if (flt(threshold) && rating5 < flt(threshold)) {
			frm.dashboard.set_headline(
				`<span class="vendor-low-rating"><b>${__("Low Rating — Review Required")}</b> (${rating5.toFixed(1)} / 5)</span>`,
				"orange"
			);
		}
	});
}
