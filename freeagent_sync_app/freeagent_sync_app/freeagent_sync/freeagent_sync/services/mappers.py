
import frappe


def customer_name_from_contact(contact: dict) -> str:
    return (
        contact.get("organisation_name")
        or " ".join(filter(None, [contact.get("first_name"), contact.get("last_name")]))
        or contact.get("email")
        or contact.get("url", "FreeAgent Contact").rstrip("/").split("/")[-1]
    )


def item_rows_from_freeagent_lines(lines: list, default_item_code: str) -> list:
    rows = []
    for line in lines or []:
        desc = line.get("description") or default_item_code
        qty = float(line.get("quantity") or 1)
        unit_price = float(line.get("price") or 0)
        rows.append({
            "item_code": default_item_code,
            "item_name": desc,
            "description": desc,
            "qty": qty,
            "rate": unit_price,
        })
    if not rows:
        rows.append({
            "item_code": default_item_code,
            "item_name": default_item_code,
            "description": default_item_code,
            "qty": 1,
            "rate": 0,
        })
    return rows
