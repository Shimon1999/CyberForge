    # VULNERABLE: no per-customer coupon redemption limit (API6 - Unrestricted Business Flow)
    result = await db.execute(text("SELECT * FROM coupons WHERE code = :c AND active = 1"), {"c": code})
    coupon = result.mappings().first()
    if not coupon:
        raise HTTPException(status_code=404, detail="Invalid coupon")
    return {"applied": True, "discount": coupon["discount_pct"]}
