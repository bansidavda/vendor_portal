# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt

"""Patch 1: back-fill Supplier.vendor_category from supplier_group.

Resolution strategy (most intelligent first, so the hardcoded part stays tiny):
  1. exact normalized name match against an existing Vendor Category,
  2. fuzzy singular/plural match (e.g. "Raw Material" -> "Raw Materials"),
  3. a small ALIAS_MAP only for genuine name mismatches.
Suppliers whose group can't be resolved are left untouched and logged.
"""

import frappe

# Only genuine name mismatches need an explicit alias; everything else is auto-resolved.
ALIAS_MAP = {
	"services": "IT Services",
	"hardware": "Machinery & Equipment",
	"distributor": "Logistics",
	"pharmaceutical": "Office Supplies",
}


def execute():
	# {normalized category name -> actual category name}
	categories = {frappe.scrub(c): c for c in frappe.get_all("Vendor Category", pluck="name")}
	if not categories:
		frappe.logger().info("populate_vendor_category_on_suppliers: no Vendor Category records; nothing to do.")
		return

	suppliers = frappe.get_all(
		"Supplier",
		filters={"supplier_group": ["is", "set"], "vendor_category": ["is", "not set"]},
		fields=["name", "supplier_group"],
	)

	mapped = 0
	unmapped = []
	for s in suppliers:
		target = _resolve_category(s.supplier_group, categories)
		if target:
			frappe.db.set_value("Supplier", s.name, "vendor_category", target, update_modified=False)
			mapped += 1
		else:
			unmapped.append((s.name, s.supplier_group))

	frappe.db.commit()

	frappe.logger().info(f"populate_vendor_category_on_suppliers: mapped {mapped} supplier(s).")
	print(f"[Patch 1] vendor_category set on {mapped} supplier(s).")
	if unmapped:
		summary = ", ".join(f"{name} (group={group})" for name, group in unmapped)
		message = f"{len(unmapped)} supplier(s) could not be auto-mapped to a Vendor Category: {summary}"
		frappe.logger().warning(f"populate_vendor_category_on_suppliers: {message}")
		print(f"[Patch 1] UNMAPPED -> {message}")


def _resolve_category(supplier_group, categories):
	"""Return the best-matching Vendor Category name, or None if it can't be resolved."""
	key = frappe.scrub(supplier_group)

	# 1) exact normalized match
	if key in categories:
		return categories[key]

	# 2) explicit alias for known mismatches
	alias = ALIAS_MAP.get(supplier_group.strip().lower())
	if alias and frappe.db.exists("Vendor Category", alias):
		return alias

	# 3) fuzzy singular/plural / prefix match ("raw_material" ~ "raw_materials")
	for ckey, cname in categories.items():
		if ckey.startswith(key) or key.startswith(ckey):
			return cname

	return None
