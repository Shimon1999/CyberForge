    # VULNERABLE: no per-patient redemption limit (API6 - Unrestricted Business Flow)
    result = await db.execute(text("SELECT * FROM prescription_codes WHERE code = :c AND active = 1"), {"c": code})
    presc = result.mappings().first()
    if not presc:
        raise HTTPException(status_code=404, detail="Invalid code")
    return {"applied": True, "discount": presc["discount_pct"]}
