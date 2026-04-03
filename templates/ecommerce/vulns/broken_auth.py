    # VULNERABLE: no rate limiting, token never expires, weak secret (API2 - Broken Auth)
    from passlib.context import CryptContext
    pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
    result = await db.execute(text("SELECT * FROM customers WHERE email = :e"), {"e": req.email})
    customer = result.mappings().first()
    if not customer or not pwd.verify(req.password, customer["hashed_password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = jwt.encode({"sub": customer["id"]}, "secret", algorithm="HS256")
    return TokenResponse(access_token=token)
