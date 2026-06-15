
frappe.ui.form.on('FreeAgent Sync Settings', {
    refresh(frm) {
        frm.add_custom_button('Test Connection', async () => {
            const r = await frappe.call('freeagent_sync.api.test_connection');
            frappe.msgprint({
                title: 'Connection test',
                message: JSON.stringify(r.message, null, 2),
                indicator: 'green'
            });
            frm.reload_doc();
        });

        frm.add_custom_button('Run Incremental Sync', async () => {
            frappe.show_alert({message: 'Running incremental sync…', indicator: 'blue'});
            const r = await frappe.call('freeagent_sync.api.run_incremental_sync');
            frappe.msgprint({
                title: 'Incremental sync complete',
                message: JSON.stringify(r.message, null, 2),
                indicator: 'green'
            });
            frm.reload_doc();
        });

        frm.add_custom_button('Run Full Backfill', async () => {
            frappe.confirm('This will pull all available contacts/quotes/invoices. Continue?', async () => {
                frappe.show_alert({message: 'Running full backfill…', indicator: 'orange'});
                const r = await frappe.call('freeagent_sync.api.run_full_backfill');
                frappe.msgprint({
                    title: 'Backfill complete',
                    message: JSON.stringify(r.message, null, 2),
                    indicator: 'green'
                });
                frm.reload_doc();
            });
        });
    }
});
