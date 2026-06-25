# Copyright (c) 2026, Sanskar Technologies Pvt Ltd and contributors
# For license information, please see license.txt

"""Creates the 'Vendor Onboarding Approval' workflow.

Run once via:
    bench --site vendor.localhost execute vendor_portal.workflow_setup.create_onboarding_workflow
"""

import frappe

WORKFLOW_NAME = "Vendor Onboarding Approval"
WF_STATES = ["Draft", "Under Review", "Approved", "Rejected"]
WF_ACTIONS = ["Submit for Review", "Approve", "Reject", "Resubmit"]


def _ensure_masters():
	"""Workflow State / Workflow Action Master records must exist before the
	Workflow can reference them."""
	for state in WF_STATES:
		if not frappe.db.exists("Workflow State", state):
			frappe.get_doc(
				{"doctype": "Workflow State", "workflow_state_name": state}
			).insert(ignore_permissions=True)
	for action in WF_ACTIONS:
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc(
				{"doctype": "Workflow Action Master", "workflow_action_name": action}
			).insert(ignore_permissions=True)


def create_onboarding_workflow():
	_ensure_masters()

	if frappe.db.exists("Workflow", WORKFLOW_NAME):
		frappe.delete_doc("Workflow", WORKFLOW_NAME, force=1)

	frappe.get_doc(
		{
			"doctype": "Workflow",
			"workflow_name": WORKFLOW_NAME,
			"document_type": "Vendor Onboarding",
			# use the existing onboarding_status field as the workflow state field
			"workflow_state_field": "onboarding_status",
			"is_active": 1,
			"send_email_alert": 0,
			"states": [
				{"state": "Draft", "doc_status": "0", "allow_edit": "Purchase User"},
				{"state": "Under Review", "doc_status": "1", "allow_edit": "Purchase Manager"},
				{"state": "Approved", "doc_status": "1", "allow_edit": "Purchase Manager"},
				{"state": "Rejected", "doc_status": "1", "allow_edit": "Purchase User"},
			],
			"transitions": [
				{
					"state": "Draft",
					"action": "Submit for Review",
					"next_state": "Under Review",
					"allowed": "Purchase User",
				},
				{
					"state": "Under Review",
					"action": "Approve",
					"next_state": "Approved",
					"allowed": "Purchase Manager",
				},
				{
					"state": "Under Review",
					"action": "Reject",
					"next_state": "Rejected",
					"allowed": "Purchase Manager",
				},
				{
					"state": "Rejected",
					"action": "Resubmit",
					"next_state": "Under Review",
					"allowed": "Purchase User",
				},
			],
		}
	).insert(ignore_permissions=True)
	frappe.db.commit()
	print(f"Workflow '{WORKFLOW_NAME}' created.")
