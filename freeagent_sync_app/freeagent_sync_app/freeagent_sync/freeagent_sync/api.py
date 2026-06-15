
import frappe
from frappe import _
from frappe.utils import now_datetime
from freeagent_sync.services.sync_service import SyncService


def _get_settings():
    return frappe.get_single("FreeAgent Sync Settings")


@frappe.whitelist()
def test_connection():
    settings = _get_settings()
    service = SyncService(settings)
    result = service.test_connection()
    settings.db_set("last_tested_on", now_datetime())
    return result


@frappe.whitelist()
def run_full_backfill():
    settings = _get_settings()
    service = SyncService(settings)
    result = service.run_full_backfill()
    settings.db_set("last_sync_on", now_datetime())
    return result


@frappe.whitelist()
def run_incremental_sync():
    settings = _get_settings()
    service = SyncService(settings)
    result = service.run_incremental()
    settings.db_set("last_sync_on", now_datetime())
    return result


def scheduled_incremental_sync():
    settings = _get_settings()
    if not settings.enabled:
        return
    service = SyncService(settings)
    service.run_incremental()
