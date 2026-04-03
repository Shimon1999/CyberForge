    # VULNERABLE: no ownership check (API1 - BOLA)
    # Any authenticated user can read any account by ID
    acct = await db.get(Account, account_id)
    if acct is None:
        raise HTTPException(status_code=404, detail="Account not found")
    return acct
