from src.database.config import supabase

TABLE = "am_subject_sections"


def list_mappings(section_id=None, subject_id=None):
    q = supabase.table(TABLE).select("*")
    if section_id:
        q = q.eq("section_id", str(section_id))
    if subject_id:
        q = q.eq("subject_id", str(subject_id))
    return q.execute().data or []


def find_mapping(section_id, subject_id):
    rows = (supabase.table(TABLE).select("*")
            .eq("section_id", str(section_id)).eq("subject_id", str(subject_id))
            .limit(1).execute().data or [])
    return rows[0] if rows else None


def insert_mapping(row):
    return supabase.table(TABLE).insert(row).execute().data or []


def update_mapping(mapping_id, values):
    return supabase.table(TABLE).update(values).eq("id", str(mapping_id)).execute().data or []


def delete_mapping(mapping_id):
    return supabase.table(TABLE).delete().eq("id", str(mapping_id)).execute().data or []
