    # VULNERABLE: v1 endpoint has no authentication (API9 - Improper Inventory Management)
    acct = await db.get(Account, account_id)
    if acct is None:
        raise HTTPException(status_code=404, detail="Not found")
    return acct
