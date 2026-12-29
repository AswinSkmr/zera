import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

ISSUER = "http://localhost:8080/realms/zera"
jwks = jwt.PyJWKClient(f"{ISSUER}/protocol/openid-connect/certs")
bearer = HTTPBearer()


def current_user(cred: HTTPAuthorizationCredentials = Depends(bearer)) -> dict:
    try:
        key = jwks.get_signing_key_from_jwt(cred.credentials)
        claims = jwt.decode(
            cred.credentials,
            key.key,
            algorithms=["RS256"],
            issuer=ISSUER,
            options={"verify_aud": False, "require": ["exp", "iss", "sub"]},
        )
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid or expired token")
    # The audience check is off, so check which client the token was issued to
    if claims.get("azp") != "zera-web":
        raise HTTPException(401, "Token was not issued for this app")
    return claims


def require_role(*roles: str):
    def check(user: dict = Depends(current_user)) -> dict:
        if not set(roles) & set(user.get("realm_access", {}).get("roles", [])):
            raise HTTPException(403, "You do not have access")
        return user

    return check