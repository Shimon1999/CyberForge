    # VULNERABLE: caller controls all fields including owner_id, ssn_last4 (API3 - Mass Assignment)
    acct = await db.get(Account, account_id)
    if acct is None:
        raise HTTPException(status_code=404, detail="Not found")
    update_data = body.model_dump(exclude_unset=False)
    for field, value in update_data.items():
        if value is not None:
            setattr(acct, field, value)
    await db.commit()
    await db.refresh(acct)
    return acct
