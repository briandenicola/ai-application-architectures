import os
from functools import lru_cache

import jwt
from fastapi import HTTPException


@lru_cache(maxsize=1)
def signing_keys():
    tenant = os.environ["TENANT_ID"]
    return jwt.PyJWKClient(
        f"https://login.microsoftonline.com/{tenant}/discovery/v2.0/keys",
        timeout=10,
    )


def authorize(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "A bearer token is required.", headers={"WWW-Authenticate": "Bearer"})
    token = authorization.removeprefix("Bearer ")
    tenant = os.environ["TENANT_ID"]
    try:
        key = signing_keys().get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            key.key,
            algorithms=["RS256"],
            audience=os.environ["API_CLIENT_ID"],
            issuer=f"https://login.microsoftonline.com/{tenant}/v2.0",
            options={"require": ["exp", "iat", "nbf", "aud", "iss", "tid", "oid"]},
        )
    except jwt.PyJWKClientConnectionError as exc:
        raise HTTPException(503, "Entra signing keys are unavailable.") from exc
    except (jwt.InvalidTokenError, jwt.PyJWKClientError) as exc:
        raise HTTPException(401, "Invalid access token.", headers={"WWW-Authenticate": "Bearer"}) from exc
    if claims["tid"] != tenant or claims.get("ver") != "2.0":
        raise HTTPException(401, "A token from this tenant's v2 issuer is required.")
    roles = claims.get("roles", [])
    if "scp" in claims or not isinstance(roles, list) or "Inventory.Read" not in roles:
        raise HTTPException(403, "The Inventory.Read application role is required.")
    return claims["oid"]
