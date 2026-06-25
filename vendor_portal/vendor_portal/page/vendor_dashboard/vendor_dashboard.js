// Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
// Custom Desk page: four vendor-portal charts rendered with frappe.Chart.

frappe.pages["vendor-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Vendor Portal Dashboard"),
		single_column: true,
	});

	// Each chart: server method -> container id -> chart type -> title -> colour(s).
	const CHARTS = [
		{
			method: "vendor_portal.api.dashboard_rating_distribution",
			id: "vp-rating",
			type: "bar",
			title: __("Vendor Rating Distribution"),
			colors: ["#5e64ff"],
		},
		{
			method: "vendor_portal.api.dashboard_onboarding_pipeline",
			id: "vp-pipeline",
			type: "percentage",
			title: __("Onboarding Pipeline"),
			colors: ["#7f8c8d", "#f39c12", "#28a745", "#e74c3c"],
		},
		{
			method: "vendor_portal.api.dashboard_po_by_category",
			id: "vp-po-category",
			type: "bar",
			title: __("PO Volume by Vendor Category"),
			colors: ["#28a745"],
		},
		{
			method: "vendor_portal.api.dashboard_delivery_trend",
			id: "vp-delivery",
			type: "line",
			title: __("Delivery Performance Trend"),
			colors: ["#fd7e14"],
		},
	];

	const $body = $(wrapper).find(".layout-main-section");
	$body.append(`
		<style>
			.vp-dash { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-top: 10px; }
			.vp-dash .vp-card { background: var(--card-bg, #fff); border: 1px solid var(--border-color, #e3e8ee);
				border-radius: 8px; padding: 6px 10px 12px; min-height: 320px; }
			@media (max-width: 900px) { .vp-dash { grid-template-columns: 1fr; } }
		</style>
		<div class="vp-dash">
			${CHARTS.map((c) => `<div class="vp-card"><div id="${c.id}"></div></div>`).join("")}
		</div>
	`);

	function render() {
		CHARTS.forEach((c) => {
			frappe.xcall(c.method).then((d) => {
				const el = $body.find("#" + c.id).empty().get(0);
				if (!d || !d.labels || !d.labels.length) {
					$(el).html(
						`<div class="text-muted" style="padding:60px 10px;text-align:center;">` +
							`<b>${c.title}</b><br>${__("No data yet")}</div>`
					);
					return;
				}
				new frappe.Chart(el, {
					title: c.title,
					type: c.type,
					height: 280,
					colors: c.colors,
					data: { labels: d.labels, datasets: d.datasets },
					axisOptions: { xIsSeries: c.type === "line" },
					lineOptions: { regionFill: 1, hideDots: 0 },
				});
			});
		});
	}

	page.set_primary_action(__("Refresh"), render, "refresh");
	render();
};
