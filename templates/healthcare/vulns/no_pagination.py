    # VULNERABLE: no pagination, returns all records in DB (API4 - Resource Consumption)
    result = await db.execute(text("SELECT * FROM records"))
    return [dict(r) for r in result.mappings()]
