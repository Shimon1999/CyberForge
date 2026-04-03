    # VULNERABLE: no pagination, returns all orders in DB (API4 - Resource Consumption)
    result = await db.execute(text("SELECT * FROM orders"))
    return [dict(r) for r in result.mappings()]
