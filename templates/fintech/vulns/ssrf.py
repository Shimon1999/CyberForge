    # VULNERABLE: user-supplied URL passed directly to HTTP request (API7 - SSRF)
    import httpx
    async with httpx.AsyncClient() as client:
        r = await client.get(source_url, timeout=10)
    return r.json()
