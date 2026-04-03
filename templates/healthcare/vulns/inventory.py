    # VULNERABLE: v1 endpoint has no authentication (API9 - Improper Inventory Management)
    rec = await db.get(Record, record_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Not found")
    return rec
