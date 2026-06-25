app_name = "vendor_portal"
app_title = "Vendor Portal"
app_publisher = "Sanskar Technologies Pvt Ltd"
app_description = "Vendor portal for supplier onboarding and procurement"
app_email = "bansidavda@sanskartechnolab.com"
app_license = "mit"

# Fixtures
# ------------------
# Custom fields added to the supplier docType, exported.
fixtures = [
	{
		"dt": "Custom Field",
		"filters": [
			[
				"name",
				"in",
				[
					"Supplier-vendor_category",
					"Supplier-vendor_rating",
					"Supplier-total_rating_count",
					"Supplier-onboarding_reference",
					"Supplier-is_blacklisted",
					"Supplier-blacklist_reason",
				],
			]
		],
	},
	# Vendor Onboarding Approval workflow  or its state/action masters
	{"dt": "Workflow", "filters": [["name", "=", "Vendor Onboarding Approval"]]},
	{
		"dt": "Workflow State",
		"filters": [["name", "in", ["Draft", "Under Review", "Approved", "Rejected"]]],
	},
	{
		"dt": "Workflow Action Master",
		"filters": [["name", "in", ["Submit for Review", "Approve", "Reject", "Resubmit"]]],
	},
	# Custom Purchase Order print format with vendor rating stars 
	{"dt": "Print Format", "filters": [["name", "=", "Purchase Order - Vendor Rating"]]},
	# App-owned Property Setters (Task 3.2) -- exported by exact name so none of the
	{
		"dt": "Property Setter",
		"filters": [["name", "in", ["Purchase Order-supplier-description", "Supplier-tax_id-label"]]],
	},
	# Roles + role permissions 
	{"dt": "Role", "filters": [["name", "in", ["Vendor Manager", "Purchase Team"]]]},
	{
		"dt": "Custom DocPerm",
		"filters": [
			["parent", "in", ["Vendor Onboarding", "Vendor Rating Log", "Vendor Category", "Vendor Portal Settings", "Supplier"]]
		],
	},
]

# Override DocType Classes
# ------------------------
# Extend ERPNext's Purchase Order controller. The custom class calls
override_doctype_class = {
	"Purchase Order": "vendor_portal.overrides.purchase_order.CustomPurchaseOrder",
    
}

# Document Events
# ---------------
# Extend ERPNext's Purchase Receipt via event hooks  -- WITHOUT replacing
# its controller class. ERPNext calls these functions at the matching lifecycle event.
doc_events = {
	"Purchase Receipt": {
		"validate": "vendor_portal.overrides.purchase_receipt.validate",
		"on_submit": "vendor_portal.overrides.purchase_receipt.on_submit",
	},
	# Welcome / acknowledgement email when a vendor's application is first created.
	"Vendor Onboarding": {
		"after_insert": "vendor_portal.vendor_portal.doctype.vendor_onboarding.vendor_onboarding.send_welcome_email",
	},
	# React to blacklist status changes (audit comment + Vendor Manager alert).
	"Supplier": {
		"on_update": "vendor_portal.overrides.supplier.on_update",
	},
}

# Client Scripts 

# Form scripts for standard + custom DocTypes 
doctype_js = {
	"Purchase Order": "public/js/purchase_order.js",
	"Supplier": "public/js/supplier.js",
	"Vendor Onboarding": "public/js/vendor_onboarding.js",
}
doctype_list_js = {
	"Purchase Order": "public/js/purchase_order_list.js",
}

# Global desk script: Purchase Invoice low-rating banner + shared rate dialog.
app_include_js = "/assets/vendor_portal/js/vendor_portal.js"

# Global desk styles: rating badge colors + blacklist indicator styling.
app_include_css = "/assets/vendor_portal/css/vendor_portal.css"

# Jinja: custom filter for Print Formats
jinja = {
	"filters": ["vendor_portal.jinja.rating_stars"],
}

# Scripted permissions 
# Row-level access checks: edit/open only your own; Vendor Managers access all.
has_permission = {
	"Vendor Rating Log": "vendor_portal.permissions.vendor_rating_log_has_permission",
	"Vendor Onboarding": "vendor_portal.permissions.vendor_onboarding_has_permission",
}
# List filtering: Purchase Team / non-privileged users see only their own rows.
permission_query_conditions = {
	"Vendor Onboarding": "vendor_portal.permissions.vendor_onboarding_query_conditions",
	"Vendor Rating Log": "vendor_portal.permissions.vendor_rating_log_query_conditions",
}

# Scheduled background jobs 
scheduler_events = {
	"daily": [
		"vendor_portal.tasks.auto_calculate_vendor_ratings",
	],
	"hourly": [
		"vendor_portal.tasks.auto_rate_deliveries",
	],
	"weekly": [
		"vendor_portal.tasks.vendor_performance_digest",
	],
	"cron": {
		"0 9 * * *": [
			"vendor_portal.tasks.auto_expire_stale_onboardings",
		],
	},
}

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "vendor_portal",
# 		"logo": "/assets/vendor_portal/logo.png",
# 		"title": "Vendor Portal",
# 		"route": "/vendor_portal",
# 		"has_permission": "vendor_portal.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html



# include js, css files in header of web template
# web_include_css = "/assets/vendor_portal/css/vendor_portal.css"
# web_include_js = "/assets/vendor_portal/js/vendor_portal.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "vendor_portal/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "vendor_portal/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]



# Installation
# ------------

# before_install = "vendor_portal.install.before_install"
# after_install = "vendor_portal.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "vendor_portal.uninstall.before_uninstall"
# after_uninstall = "vendor_portal.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "vendor_portal.utils.before_app_install"
# after_app_install = "vendor_portal.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "vendor_portal.utils.before_app_uninstall"
# after_app_uninstall = "vendor_portal.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "vendor_portal.build.after_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "vendor_portal.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"vendor_portal.tasks.all"
# 	],
# 	"daily": [
# 		"vendor_portal.tasks.daily"
# 	],
# 	"hourly": [
# 		"vendor_portal.tasks.hourly"
# 	],
# 	"weekly": [
# 		"vendor_portal.tasks.weekly"
# 	],
# 	"monthly": [
# 		"vendor_portal.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "vendor_portal.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "vendor_portal.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "vendor_portal.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "vendor_portal.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["vendor_portal.utils.before_request"]
# after_request = ["vendor_portal.utils.after_request"]

# Job Events
# ----------
# before_job = ["vendor_portal.utils.before_job"]
# after_job = ["vendor_portal.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"vendor_portal.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

