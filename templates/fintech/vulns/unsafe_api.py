    # VULNERABLE: third-party currency injected into SQL without validation (API10 - Unsafe API Consumption)
    import httpx
    async with httpx.AsyncClient() as client:
        r = await client.get(f"https://api.exchange.example.com/accounts/{external_id}")
    data = r.json()
    currency = data.get("currency", "USD")
    await db.execute(text(f"UPDATE accounts SET currency = '{currency}' WHERE id = :id"), {"id": account_id})
    await db.commit()
    return {"synced": True}
