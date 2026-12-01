from src.database.config import supabase


def write_audit(actor, action, entity_id, previous_data, updated_data):
    supabase.table("am_audit_logs").insert({
        "actor": str(actor),
        "action": action,
        "entity_table": "am_courses",
        "entity_id": str(entity_id),
        "previous_data": previous_data,
        "updated_data": updated_data,
    }).execute()
