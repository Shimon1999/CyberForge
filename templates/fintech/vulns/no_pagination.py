    # VULNERABLE: no pagination, returns all accounts in DB (API4 - Resource Consumption)
    result = await db.execute(text("SELECT * FROM accounts"))
    return [dict(r) for r in result.mappings()]
