// Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
// Vendor Onboarding client script (Task 2.1 C). Loaded via doctype_js in hooks.py.

const ONBOARDING_API = "vendor_portal.vendor_portal.doctype.vendor_onboarding.vendor_onboarding";
// Standard GSTIN format (client-side mirror of the server validation, for faster UX).
const GSTIN_RE = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]$/;

frappe.ui.form.on("Vendor Onboarding", {
	refresh(frm) {
		add_approval_buttons(frm);
		show_document_progress(frm);
	},

	vendor_category(frm) {
		show_category_threshold(frm);
	},

	validate(frm) {
		// Redundant with the server check, but gives instant feedback.
		if (frm.doc.gst_number && !GSTIN_RE.test(frm.doc.gst_number.trim().toUpperCase())) {
			frappe.throw(__("Invalid GST Number format. Expected 15 characters, e.g. 27ABCDE1234F1Z5."));
		}
	},
});

// Approve / Reject buttons -> call the whitelisted APIs (Purchase Manager, Under Review only).
function add_approval_buttons(frm) {
	const can_review =
		frm.doc.docstatus === 1 &&
		frm.doc.onboarding_status === "Under Review" &&
		frappe.user.has_role("Purchase Manager");
	if (!can_review) return;

	frm.add_custom_button(__("Approve"), () => {
		frappe.confirm(__("Approve this onboarding and create the linked Supplier?"), () => {
			frappe.xcall(`${ONBOARDING_API}.approve_onboarding`, { onboarding_name: frm.doc.name }).then(() => {
				frappe.show_alert({ message: __("Onboarding approved"), indicator: "green" });
				frm.reload_doc();
			});
		});
	}).addClass("btn-primary");

	frm.add_custom_button(__("Reject"), () => {
		frappe.prompt(
			{ fieldtype: "Small Text", fieldname: "reason", label: __("Rejection Reason"), reqd: 1 },
			(values) => {
				frappe
					.xcall(`${ONBOARDING_API}.reject_onboarding`, {
						onboarding_name: frm.doc.name,
						reason: values.reason,
					})
					.then(() => {
						frappe.show_alert({ message: __("Onboarding rejected"), indicator: "orange" });
						frm.reload_doc();
					});
			},
			__("Reject Onboarding"),
			__("Reject")
		);
	});
}

// On category select, fetch + show its minimum rating threshold.
function show_category_threshold(frm) {
	if (!frm.doc.vendor_category) return;
	frappe.db.get_value("Vendor Category", frm.doc.vendor_category, "minimum_rating_threshold").then((r) => {
		const threshold = r.message && r.message.minimum_rating_threshold;
		if (threshold != null) {
			frm.dashboard.set_headline(
				__("Minimum Rating Threshold for {0}: {1}", [frm.doc.vendor_category, threshold])
			);
		}
	});
}

// "X of Y documents verified" progress indicator from the child table.
function show_document_progress(frm) {
	const docs = frm.doc.documents || [];
	if (!docs.length) return;
	const verified = docs.filter((d) => cint(d.is_verified)).length;
	frm.dashboard.add_indicator(
		__("{0} of {1} documents verified", [verified, docs.length]),
		verified === docs.length ? "green" : "orange"
	);
}
