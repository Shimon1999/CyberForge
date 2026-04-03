# Fintech API Routes
# CF_INJECT markers are replaced by VulnInjector at generation time

@router.get("/accounts/{account_id}")
async def get_account(account_id: str, user=Depends(current_user), db=Depends(get_db)):
    # CF_INJECT: bola
    acct = await db.get(Account, account_id)
    if acct is None:
        raise HTTPException(status_code=404, detail="Account not found")
    if str(acct.owner_id) != str(user.id):
        raise HTTPException(status_code=403, detail="Forbidden")
    return acct
