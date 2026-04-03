    # VULNERABLE: no ownership check — any authenticated patient reads any record (API1 - BOLA)
    rec = await db.get(Record, record_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Record not found")
    return rec
