    # VULNERABLE: v1 endpoint has no authentication (API9 - Improper Inventory Management)
    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Not found")
    return order
