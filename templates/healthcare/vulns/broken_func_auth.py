    # VULNERABLE: no server-side admin check (API5 - Broken Function Level Auth)
    result = await db.execute(text("SELECT * FROM records"))
    return [dict(r) for r in result.mappings()]
