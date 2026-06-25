# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, now_datetime, validate_email_address

from vendor_portal.utils import default_country, setting

# GSTIN: 2-digit state code + 10-char PAN + 1 entity code + "Z" + 1 check digit.
GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]$")
# PAN: AAAAA9999A (5 letters, 4 digits, 1 letter).
PAN_REGEX = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")

DEFAULT_SUPPLIER_TYPE = "Company"

# Data-driven map: Vendor Onboarding field -> Supplier field. To map an extra
# field onto the auto-created Supplier in future, just add one entry here.
ONBOARDING_TO_SUPPLIER = {
	"supplier_name": "supplier_name",
	"vendor_category": "vendor_category",
}


class VendorOnboarding(Document):
	# hooks
	def validate(self):
		self.validate_gst_number()
		self.validate_pan_number()
		self.validate_email()
		# Heavier checks only matter once the record is being put forward for review.
		if self.docstatus == 1:
			self.validate_minimum_documents()
			self.check_duplicate_gst()

	def on_submit(self):
		self.db_set("onboarding_status", "Under Review")

	def on_update_after_submit(self):
		"""Wire the Workflow buttons to the business logic (idempotent)."""
		if self.onboarding_status == "Approved":
			self._apply_approval()
		elif self.onboarding_status == "Rejected" and not self.reviewed_by:
			self._stamp_review()
			notify_vendor(self, approved=False)

	# validations
	def validate_gst_number(self):
		if not self.gst_number:
			# GST requirement is configurable, not hardcoded.
			if cint(setting("require_gst_verification")):
				frappe.throw(_("GST Number is required (per Vendor Portal Settings)."))
			return
		self.gst_number = self.gst_number.strip().upper()
		if not GSTIN_REGEX.match(self.gst_number):
			frappe.throw(
				_(
					"Invalid GST Number '{0}'. Expected 15 characters: "
					"2-digit state code + 10-char PAN + entity code + 'Z' + check digit."
				).format(self.gst_number)
			)

	def validate_pan_number(self):
		if self.pan_number:
			self.pan_number = self.pan_number.strip().upper()
			if not PAN_REGEX.match(self.pan_number):
				frappe.throw(
					_("Invalid PAN '{0}'. Expected format: AAAAA9999A (5 letters, 4 digits, 1 letter).").format(
						self.pan_number
					)
				)

	def validate_email(self):
		if self.email:
			validate_email_address(self.email, throw=True)

	def validate_minimum_documents(self):
		min_required = cint(setting("min_documents_required"))
		attached = len(self.documents or [])
		if min_required and attached < min_required:
			frappe.throw(
				_("At least {0} document(s) are required as per Vendor Portal Settings; only {1} attached.").format(
					min_required, attached
				)
			)

	def check_duplicate_gst(self):
		if not self.gst_number:
			return

		dup_onboarding = frappe.db.get_value(
			"Vendor Onboarding",
			{"gst_number": self.gst_number, "onboarding_status": "Approved", "name": ["!=", self.name or ""]},
			"name",
		)
		if dup_onboarding:
			frappe.throw(
				_("An approved Vendor Onboarding ({0}) already exists with GST Number {1}.").format(
					dup_onboarding, self.gst_number
				)
			)

		if frappe.get_meta("Supplier").has_field("tax_id"):
			dup_supplier = frappe.db.get_value("Supplier", {"tax_id": self.gst_number, "disabled": 0}, "name")
			if dup_supplier:
				frappe.throw(
					_("An active Supplier ({0}) already exists with GST Number {1}.").format(
						dup_supplier, self.gst_number
					)
				)

	# internal helpers
	def _stamp_review(self):
		if not self.reviewed_by:
			self.db_set("reviewed_by", frappe.session.user)
		if not self.review_date:
			self.db_set("review_date", now_datetime())

	def _apply_approval(self):
		"""Approval side-effects: optionally create the Supplier, stamp reviewer, notify."""
		self._stamp_review()
		# Supplier creation is governed by the Vendor Portal Settings toggle.
		if cint(setting("auto_create_supplier")) and not self.linked_supplier:
			self.db_set("linked_supplier", create_supplier_from_onboarding(self))
		notify_vendor(self, approved=True)


# helpers
def create_supplier_from_onboarding(doc):
	"""Create (idempotently) an ERPNext Supplier + Address + Contact + Bank Account.
	Returns the Supplier name."""
	if doc.linked_supplier and frappe.db.exists("Supplier", doc.linked_supplier):
		return doc.linked_supplier
	existing = frappe.db.get_value("Supplier", {"onboarding_reference": doc.name}, "name")
	if existing:
		return existing

	supplier_group = setting("default_supplier_group") or frappe.db.get_value(
		"Supplier Group", {"is_group": 0}, "name"
	)

	supplier_data = {
		"doctype": "Supplier",
		"supplier_group": supplier_group,
		"supplier_type": DEFAULT_SUPPLIER_TYPE,
		"onboarding_reference": doc.name,
	}
	# Data-driven copy of mapped fields (extend ONBOARDING_TO_SUPPLIER to add more).
	for src, dest in ONBOARDING_TO_SUPPLIER.items():
		if doc.get(src):
			supplier_data[dest] = doc.get(src)

	supplier = frappe.get_doc(supplier_data)
	if doc.gst_number and supplier.meta.has_field("tax_id"):
		supplier.tax_id = doc.gst_number
	supplier.insert(ignore_permissions=True)

	_create_address(doc, supplier.name)
	_create_contact(doc, supplier.name)
	_create_bank_account(doc, supplier.name)
	return supplier.name


def _create_address(doc, supplier_name):
	frappe.get_doc(
		{
			"doctype": "Address",
			"address_title": doc.supplier_name,
			"address_type": "Billing",
			"address_line1": doc.address_line_1,
			"city": doc.city,
			"state": doc.state,
			"pincode": doc.pincode,
			"country": default_country(),
			"email_id": doc.email,
			"phone": doc.phone,
			"links": [{"link_doctype": "Supplier", "link_name": supplier_name}],
		}
	).insert(ignore_permissions=True)


def _create_contact(doc, supplier_name):
	contact = frappe.get_doc(
		{
			"doctype": "Contact",
			"first_name": doc.contact_person or doc.supplier_name,
			"links": [{"link_doctype": "Supplier", "link_name": supplier_name}],
		}
	)
	if doc.email:
		contact.append("email_ids", {"email_id": doc.email, "is_primary": 1})
	if doc.phone:
		contact.append("phone_nos", {"phone": doc.phone, "is_primary_phone": 1, "is_primary_mobile_no": 1})
	contact.insert(ignore_permissions=True)


def _create_bank_account(doc, supplier_name):
	"""Best-effort: a bank-account failure must never block onboarding approval."""
	if not (doc.bank_name and doc.bank_account_number):
		return
	try:
		if not frappe.db.exists("Bank", doc.bank_name):
			frappe.get_doc({"doctype": "Bank", "bank_name": doc.bank_name}).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "Bank Account",
				"account_name": f"{doc.supplier_name} - Primary",
				"bank": doc.bank_name,
				"party_type": "Supplier",
				"party": supplier_name,
				"bank_account_no": doc.bank_account_number,
				"branch_code": doc.ifsc_code,
			}
		).insert(ignore_permissions=True)
	except Exception:
		frappe.log_error(frappe.get_traceback(), f"Bank Account creation failed for {supplier_name}")


def send_welcome_email(doc, method=None):
	"""after_insert hook (hooks.py > doc_events): acknowledge a freshly submitted
	onboarding application to the vendor's email. A missing email account is logged,
	never raised, so onboarding creation never fails because of mail."""
	if not doc.email:
		return
	try:
		frappe.sendmail(
			recipients=[doc.email],
			subject=_("Welcome — Vendor Onboarding Received: {0}").format(doc.name),
			message=_(
				"Dear {0},<br><br>Thank you for registering as a vendor. We have received your "
				"onboarding application <b>{1}</b> and our team will review it shortly.<br><br>"
				"You will be notified once it has been approved or if further details are required."
			).format(doc.supplier_name or _("Vendor"), doc.name),
		)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "Vendor Onboarding welcome email failed")


def notify_vendor(doc, approved):
	if not doc.email:
		return
	try:
		if approved:
			subject = _("Vendor Onboarding Approved: {0}").format(doc.name)
			message = _("Dear {0},<br><br>Your vendor onboarding application <b>{1}</b> has been approved.").format(
				doc.supplier_name, doc.name
			)
			if doc.linked_supplier:
				message += _("<br>Your supplier record is <b>{0}</b>.").format(doc.linked_supplier)
		else:
			subject = _("Vendor Onboarding Rejected: {0}").format(doc.name)
			message = _(
				"Dear {0},<br><br>Your vendor onboarding application <b>{1}</b> has been rejected.<br>Reason: {2}"
			).format(doc.supplier_name, doc.name, doc.rejection_reason or "")
		frappe.sendmail(recipients=[doc.email], subject=subject, message=message)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "Vendor Onboarding notification failed")


def _ensure_approver_permission():
	# Approver role is configurable in Vendor Portal Settings (default Purchase Manager).
	role = setting("approver_role")
	if role not in frappe.get_roles(frappe.session.user):
		frappe.throw(
			_("Only users with the {0} role can perform this action.").format(role),
			frappe.PermissionError,
		)


# whitelisted API
@frappe.whitelist()
def approve_onboarding(onboarding_name):
	"""Approve an onboarding record: optionally create the linked Supplier and notify the vendor."""
	_ensure_approver_permission()
	doc = frappe.get_doc("Vendor Onboarding", onboarding_name)

	if doc.docstatus != 1:
		frappe.throw(_("Only submitted onboarding records (Under Review) can be approved."))
	if doc.onboarding_status == "Approved":
		frappe.throw(_("Onboarding {0} is already approved.").format(doc.name))

	doc.db_set("onboarding_status", "Approved")
	doc._apply_approval()

	doc.reload()
	frappe.db.commit()
	return {"onboarding": doc.name, "supplier": doc.linked_supplier, "status": "Approved"}


@frappe.whitelist()
def reject_onboarding(onboarding_name, reason):
	"""Reject an onboarding record with a reason and notify the vendor."""
	_ensure_approver_permission()
	if not (reason and reason.strip()):
		frappe.throw(_("A rejection reason is required."))

	doc = frappe.get_doc("Vendor Onboarding", onboarding_name)
	if doc.docstatus != 1:
		frappe.throw(_("Only submitted onboarding records (Under Review) can be rejected."))

	doc.db_set("onboarding_status", "Rejected")
	doc.db_set("rejection_reason", reason.strip())
	doc._stamp_review()

	doc.reload()
	notify_vendor(doc, approved=False)
	frappe.db.commit()
	return {"onboarding": doc.name, "status": "Rejected"}
