// Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
// For license information, please see license.txt

frappe.query_reports["Vendor Performance Report"] = {
	filters: [
		{
			fieldname: "vendor_category",
			label: __("Vendor Category"),
			fieldtype: "Link",
			options: "Vendor Category",
		},
		{
			fieldname: "supplier",
			label: __("Supplier"),
			fieldtype: "Link",
			options: "Supplier",
		},
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
		},
		{
			fieldname: "min_rating",
			label: __("Minimum Rating"),
			fieldtype: "Float",
			description: __("Show suppliers whose overall rating (out of 5) is at least this value."),
		},
	],

	// Color overall-rating cells by band (uses the same palette as the desk CSS).
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "overall_rating" && data && data.overall_rating) {
			const r = flt(data.overall_rating);
			const color = r >= 4 ? "#2ecc71" : r >= 2.5 ? "#f39c12" : "#e74c3c";
			value = `<span style="color:${color};font-weight:600">${value}</span>`;
		}
		return value;
	},
};
