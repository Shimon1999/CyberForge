    # VULNERABLE: no rate limiting, token never expires, weak secret (API2 - Broken Auth)
    from passlib.context import CryptContext
    pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
    result = await db.execute(text("SELECT * FROM users WHERE email = :e"), {"e": req.email})
    user = result.mappings().first()
    if not user or not pwd.verify(req.password, user["hashed_password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = jwt.encode({"sub": user["id"]}, "secret", algorithm="HS256")
    return TokenResponse(access_token=token)
