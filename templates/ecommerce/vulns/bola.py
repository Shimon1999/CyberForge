    # VULNERABLE: no ownership check — any authenticated customer reads any order (API1 - BOLA)
    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return order
