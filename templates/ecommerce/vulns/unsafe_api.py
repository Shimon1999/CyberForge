    # VULNERABLE: third-party status injected into SQL without validation (API10 - Unsafe API Consumption)
    import httpx
    async with httpx.AsyncClient() as client:
        r = await client.get(f"https://api.payments.example.com/orders/{external_id}")
    data = r.json()
    status = data.get("status", "pending")
    await db.execute(text(f"UPDATE orders SET status = '{status}' WHERE id = :id"), {"id": order_id})
    await db.commit()
    return {"synced": True}
