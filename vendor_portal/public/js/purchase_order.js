// Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
// Purchase Order client script (Task 2.1 A). Loaded via doctype_js in hooks.py.

// Debounced so the supplier-select + the follow-up refresh (party-details fetch)
// collapse into ONE headline update -> no double blink. We also never clear the
// headline before re-setting it; set_headline replaces it in place.
const render_supplier_insight = frappe.utils.debounce((frm) => {
	const supplier = frm.doc.supplier;
	if (!supplier) {
		frm.dashboard.clear_headline();
		frm.enable_save();
		return;
	}

	frappe.db
		.get_value("Supplier", supplier, [
			"is_blacklisted",
			"blacklist_reason",
			"vendor_rating",
			"vendor_category",
			"total_rating_count",
		])
		.then((r) => {
			if (frm.doc.supplier !== supplier) return; // supplier changed while fetching
			const s = r.message || {};
			if (cint(s.is_blacklisted)) {
				const reason = s.blacklist_reason ? " Reason: " + frappe.utils.escape_html(s.blacklist_reason) : "";
				frm.dashboard.set_headline(
					`<span class="vendor-blacklist-banner"><span class="blacklist-icon">⚠</span><b>WARNING: This supplier is blacklisted!</b>${reason}</span>`,
					"red"
				);
				frm.disable_save();
			} else {
				const rating5 = (flt(s.vendor_rating) * 5).toFixed(1);
				frm.dashboard.set_headline(
					__("Vendor Rating: {0} / 5 | Category: {1} | Total Ratings: {2}", [
						rating5,
						s.vendor_category || __("Not set"),
						cint(s.total_rating_count),
					])
				);
				frm.enable_save();
			}
		});
}, 150);

frappe.ui.form.on("Purchase Order", {
	refresh(frm) {
		render_supplier_insight(frm);
		add_rating_history_button(frm);
		add_rate_supplier_button(frm);
	},
	supplier(frm) {
		render_supplier_insight(frm);
	},
});

// "View Vendor Rating History" -> dialog with a table of this supplier's rating logs.
function add_rating_history_button(frm) {
	if (!frm.doc.supplier) return;
	frm.add_custom_button(
		__("View Vendor Rating History"),
		() => {
			frappe.xcall("vendor_portal.api.get_supplier_rating_logs", { supplier: frm.doc.supplier }).then((rows) => {
				rows = rows || [];
				const body = rows.length
					? rows
							.map(
								(d) => `<tr>
							<td>${frappe.datetime.str_to_user(d.rating_date) || ""}</td>
							<td>${d.rating_type || ""}</td>
							<td>${format_number(d.score, null, 1)}</td>
							<td>${frappe.utils.escape_html(d.remarks || "")}</td>
						</tr>`
							)
							.join("")
					: `<tr><td colspan="4" class="text-muted text-center">${__("No ratings yet")}</td></tr>`;

				new frappe.ui.Dialog({
					title: __("Vendor Rating History"),
					size: "large",
					fields: [
						{
							fieldtype: "HTML",
							fieldname: "history",
							options: `<table class="table table-bordered">
								<thead><tr>
									<th>${__("Date")}</th><th>${__("Type")}</th><th>${__("Score")}</th><th>${__("Remarks")}</th>
								</tr></thead>
								<tbody>${body}</tbody>
							</table>`,
						},
					],
				}).show();
			});
		},
		__("Actions")
	);
}

// "Rate This Supplier" (after submit) -> dialog -> creates a Vendor Rating Log.
function add_rate_supplier_button(frm) {
	if (frm.doc.docstatus !== 1 || !frm.doc.supplier) return;
	frm.add_custom_button(__("Rate This Supplier"), () => {
		frappe.xcall("vendor_portal.api.get_rating_types").then((types) => {
			const dialog = new frappe.ui.Dialog({
				title: __("Rate Supplier: {0}", [frm.doc.supplier]),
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
						.xcall("vendor_portal.api.add_rating_log", {
							supplier: frm.doc.supplier,
							rating_type: values.rating_type,
							score: flt(values.score) * 5, // Rating control stores a 0-1 fraction
							remarks: values.remarks,
							purchase_order: frm.doc.name,
						})
						.then((name) => {
							frappe.show_alert({ message: __("Rating {0} created", [name]), indicator: "green" });
							dialog.hide();
						});
				},
			});
			dialog.show();
		});
	});
}
