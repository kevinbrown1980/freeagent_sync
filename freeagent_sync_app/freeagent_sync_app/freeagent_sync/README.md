
# FreeAgent Sync for ERPNext / Frappe

A production-ready starter app to synchronise **FreeAgent -> ERPNext** for the migration phase where FreeAgent remains the source of truth for contacts, quotations and invoices.

## What this app does
- Stores sync settings in a Frappe **Single DocType** (`FreeAgent Sync Settings`)
- Uses a scheduled job to pull data from FreeAgent
- Refreshes FreeAgent OAuth tokens automatically
- Creates / updates:
  - `Customer`
  - `Quotation`
  - `Sales Invoice`
- Tracks cross-system mappings in `FreeAgent Sync Record`
- Writes operational logs to `FreeAgent Sync Log`
- Exposes whitelisted methods so you can run syncs from the Desk UI / a custom page

## Important assumptions
This app is intentionally opinionated and safe:
- **Source of truth for now**: FreeAgent
- **Direction**: one-way (`FreeAgent -> ERPNext`)
- **Payments**: intentionally not imported by default until you finalise account mapping
- **VAT / taxes**: mirrored as values; you should finalise tax templates before enabling submission to production workflows
- **Submit behaviour**: documents are created as Draft by default for safe rollout; you can change this later

## Supported ERP/Frappe versions
Designed as a Frappe app for modern ERPNext/Frappe versions with scheduler support and Desk DocTypes.

## Installation (bench app route)
From your bench folder on the server:

```bash
cd /home/frappe/frappe-bench
mkdir -p apps
cp -r /path/to/freeagent_sync apps/freeagent_sync
bench --site YOURSITE install-app freeagent_sync
bench --site YOURSITE migrate
bench restart
```

If you want to install from git instead:

```bash
cd /home/frappe/frappe-bench
bench get-app /path/to/git/repo/freeagent_sync
bench --site YOURSITE install-app freeagent_sync
bench --site YOURSITE migrate
bench restart
```

## First-time setup in the GUI
1. Open **FreeAgent Sync Settings** in the Desk
2. Enter:
   - FreeAgent client ID
   - FreeAgent client secret
   - FreeAgent refresh token
   - FreeAgent base URL (`https://api.freeagent.com` or sandbox)
   - Your ERP company
   - Default customer group
   - Default territory
   - Default item code (for service lines)
   - Default receivable account
   - Default income account
   - Default cost centre
3. Tick which sync modules you want enabled
4. Click **Test Connection**
5. Click **Run Full Backfill** once
6. Afterwards rely on scheduler / **Run Incremental Sync**

## Getting a FreeAgent refresh token
You already have the secrets. If you still need to generate or refresh them, use your FreeAgent developer app, complete the OAuth authorisation flow, and persist the refresh token returned by the token exchange. The app will use the refresh token to rotate access tokens automatically.

## Suggested rollout
### Phase 1 - Safe shadow mode
- Enable contacts + quotes + invoices
- Keep created documents in Draft
- Reconcile 10-20 live records manually

### Phase 2 - Controlled operational use
- Allow sales team / ops to use ERPNext reporting and CRM
- Keep invoice generation in FreeAgent

### Phase 3 - Cutover
- Reverse the source of truth once ERPNext is fully operational

## Scheduler
This app registers an `hourly` scheduler event. Adjust in `hooks.py` if you want a different cadence.

## Troubleshooting
### Check pending jobs
```bash
bench doctor
bench --site YOURSITE show-pending-jobs
```

### Open site console
```bash
bench --site YOURSITE console
```

### Run a sync manually from Python
```python
from freeagent_sync.api import run_incremental_sync
run_incremental_sync()
```

## Security notes
- Secrets are stored in Frappe Password fields and accessed with `get_password`
- Do not hard-code tokens into source files
- Restrict DocType access to System Manager / Accounts Manager roles
- Test on a staging site before using on production
