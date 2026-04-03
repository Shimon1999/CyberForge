    # VULNERABLE: third-party diagnosis injected into SQL without validation (API10 - Unsafe API Consumption)
    import httpx
    async with httpx.AsyncClient() as client:
        r = await client.get(f"https://api.healthdata.example.com/records/{external_id}")
    data = r.json()
    diagnosis = data.get("diagnosis", "Unknown")
    await db.execute(text(f"UPDATE records SET diagnosis = '{diagnosis}' WHERE id = :id"), {"id": record_id})
    await db.commit()
    return {"synced": True}
