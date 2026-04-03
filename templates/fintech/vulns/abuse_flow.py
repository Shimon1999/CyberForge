    # VULNERABLE: no per-user redemption limit (API6 - Unrestricted Business Flow)
    result = await db.execute(text("SELECT * FROM promotions WHERE code = :c AND active = 1"), {"c": code})
    promo = result.mappings().first()
    if not promo:
        raise HTTPException(status_code=404, detail="Invalid code")
    return {"applied": True, "discount": promo["discount_pct"]}
