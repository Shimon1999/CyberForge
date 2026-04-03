    # VULNERABLE: caller controls all fields including owner_id, promo_code (API3 - Mass Assignment)
    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Not found")
    update_data = body.model_dump(exclude_unset=False)
    for field, value in update_data.items():
        if value is not None:
            setattr(order, field, value)
    await db.commit()
    await db.refresh(order)
    return order
