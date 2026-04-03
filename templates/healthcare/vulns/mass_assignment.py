    # VULNERABLE: caller controls all fields including owner_id, treatment_notes (API3 - Mass Assignment)
    rec = await db.get(Record, record_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Not found")
    update_data = body.model_dump(exclude_unset=False)
    for field, value in update_data.items():
        if value is not None:
            setattr(rec, field, value)
    await db.commit()
    await db.refresh(rec)
    return rec
