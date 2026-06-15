
from __future__ import annotations
import hashlib
import json
import frappe
from frappe.utils import now_datetime
from freeagent_sync.services.freeagent_client import FreeAgentClient
from freeagent_sync.services.mappers import customer_name_from_contact, item_rows_from_freeagent_lines


class SyncService:
    def __init__(self, settings):
        self.settings = settings
        self.client = FreeAgentClient(settings)

    def log(self, level, message, payload=None):
        doc = frappe.get_doc({
            "doctype": "FreeAgent Sync Log",
            "level": level,
            "message": message,
            "payload": json.dumps(payload or {}, default=str)[:100000],
        })
        doc.insert(ignore_permissions=True)
        return doc.name

    def test_connection(self):
        me = self.client.get("/v2/company")
        self.log("INFO", "FreeAgent connection test succeeded", me)
        return {
            "ok": True,
            "company": me.get("company", {})
        }

    def run_full_backfill(self):
        counts = {"contacts": 0, "estimates": 0, "invoices": 0}
        if self.settings.sync_contacts:
            for c in self.client.iter_collection("/v2/contacts"):
                self.upsert_contact(c)
                counts["contacts"] += 1
        if self.settings.sync_estimates:
            for e in self.client.iter_collection("/v2/estimates"):
                self.upsert_estimate(e)
                counts["estimates"] += 1
        if self.settings.sync_invoices:
            for i in self.client.iter_collection("/v2/invoices"):
                self.upsert_invoice(i)
                counts["invoices"] += 1
        self.log("INFO", "Full backfill complete", counts)
        return counts

    def run_incremental(self):
        updated_since = self.settings.last_remote_updated_at
        latest_seen = updated_since
        counts = {"contacts": 0, "estimates": 0, "invoices": 0}
        # Separate passes are simpler and safer during migration
        if self.settings.sync_contacts:
            for c in self.client.iter_collection("/v2/contacts", updated_since=updated_since):
                self.upsert_contact(c)
                latest_seen = max([x for x in [latest_seen, c.get("updated_at")] if x], default=latest_seen)
                counts["contacts"] += 1
        if self.settings.sync_estimates:
            for e in self.client.iter_collection("/v2/estimates", updated_since=updated_since):
                self.upsert_estimate(e)
                latest_seen = max([x for x in [latest_seen, e.get("updated_at")] if x], default=latest_seen)
                counts["estimates"] += 1
        if self.settings.sync_invoices:
            for i in self.client.iter_collection("/v2/invoices", updated_since=updated_since):
                self.upsert_invoice(i)
                latest_seen = max([x for x in [latest_seen, i.get("updated_at")] if x], default=latest_seen)
                counts["invoices"] += 1
        if latest_seen:
            self.settings.db_set("last_remote_updated_at", latest_seen, update_modified=False)
        self.log("INFO", "Incremental sync complete", counts)
        return counts

    def _checksum(self, payload: dict) -> str:
        return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()

    def _get_record(self, external_type: str, external_id: str):
        name = frappe.db.get_value("FreeAgent Sync Record", {
            "external_type": external_type,
            "external_id": external_id,
        })
        return frappe.get_doc("FreeAgent Sync Record", name) if name else None

    def _upsert_record(self, external_type: str, external_id: str, erp_doctype: str, erp_name: str, payload: dict):
        checksum = self._checksum(payload)
        rec = self._get_record(external_type, external_id)
        if rec:
            rec.erp_doctype = erp_doctype
            rec.erp_name = erp_name
            rec.last_checksum = checksum
            rec.last_synced_on = now_datetime()
            rec.last_status = "Success"
            rec.save(ignore_permissions=True)
            return rec
        rec = frappe.get_doc({
            "doctype": "FreeAgent Sync Record",
            "external_type": external_type,
            "external_id": external_id,
            "erp_doctype": erp_doctype,
            "erp_name": erp_name,
            "last_checksum": checksum,
            "last_synced_on": now_datetime(),
            "last_status": "Success",
        })
        rec.insert(ignore_permissions=True)
        return rec

    def upsert_contact(self, contact: dict):
        external_id = contact.get("url")
        customer_name = customer_name_from_contact(contact)
        existing = self._get_record("contact", external_id)
        if existing and frappe.db.exists("Customer", existing.erp_name):
            customer = frappe.get_doc("Customer", existing.erp_name)
        else:
            customer = frappe.new_doc("Customer")

        customer.customer_name = customer_name
        customer.customer_group = self.settings.default_customer_group
        customer.territory = self.settings.default_territory
        customer.customer_type = "Company" if contact.get("organisation_name") else "Individual"
        if customer.is_new():
            customer.insert(ignore_permissions=True)
        else:
            customer.save(ignore_permissions=True)

        self._upsert_record("contact", external_id, "Customer", customer.name, contact)
        return customer.name

    def _resolve_customer_from_contact_ref(self, contact_ref: str) -> str:
        rec = self._get_record("contact", contact_ref)
        if rec and frappe.db.exists("Customer", rec.erp_name):
            return rec.erp_name
        contact = self.client.get(contact_ref.replace(self.client.base_url, ""))["contact"]
        return self.upsert_contact(contact)

    def upsert_estimate(self, estimate: dict):
        external_id = estimate.get("url")
        customer_name = self._resolve_customer_from_contact_ref(estimate.get("contact")) if estimate.get("contact") else None
        existing = self._get_record("estimate", external_id)
        if existing and frappe.db.exists("Quotation", existing.erp_name):
            doc = frappe.get_doc("Quotation", existing.erp_name)
        else:
            doc = frappe.new_doc("Quotation")

        if customer_name:
            doc.party_name = customer_name
        doc.quotation_to = "Customer"
        doc.company = self.settings.company
        doc.transaction_date = estimate.get("dated_on")
        doc.valid_till = estimate.get("expires_on") or estimate.get("dated_on")
        doc.items = []
        for row in item_rows_from_freeagent_lines(estimate.get("estimate_items", []), self.settings.default_item_code):
            doc.append("items", row)

        if doc.is_new():
            doc.insert(ignore_permissions=True)
        else:
            doc.save(ignore_permissions=True)
        self._upsert_record("estimate", external_id, "Quotation", doc.name, estimate)
        return doc.name

    def upsert_invoice(self, invoice: dict):
        external_id = invoice.get("url")
        customer_name = self._resolve_customer_from_contact_ref(invoice.get("contact")) if invoice.get("contact") else None
        existing = self._get_record("invoice", external_id)
        if existing and frappe.db.exists("Sales Invoice", existing.erp_name):
            doc = frappe.get_doc("Sales Invoice", existing.erp_name)
            doc.items = []
        else:
            doc = frappe.new_doc("Sales Invoice")

        doc.company = self.settings.company
        doc.customer = customer_name
        doc.posting_date = invoice.get("dated_on")
        if self.settings.due_date_from_freeagent and invoice.get("due_on"):
            doc.due_date = invoice.get("due_on")
        doc.debit_to = self.settings.default_receivable_account
        doc.cost_center = self.settings.default_cost_center
        doc.items = []
        for row in item_rows_from_freeagent_lines(invoice.get("invoice_items", []), self.settings.default_item_code):
            row["income_account"] = self.settings.default_income_account
            row["cost_center"] = self.settings.default_cost_center
            doc.append("items", row)

        # Safe rollout: keep draft unless explicitly enabled
        if doc.is_new():
            doc.insert(ignore_permissions=True)
        else:
            doc.save(ignore_permissions=True)

        if self.settings.submit_after_sync and doc.docstatus == 0:
            try:
                doc.submit()
            except Exception:
                frappe.log_error(frappe.get_traceback(), "FreeAgent Sync submit error")
                self.log("ERROR", f"Failed to submit Sales Invoice {doc.name}", invoice)

        self._upsert_record("invoice", external_id, "Sales Invoice", doc.name, invoice)
        return doc.name
