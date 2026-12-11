import json
import logging
import re
import ssl
import uuid
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

import httpx

logger = logging.getLogger(__name__)


class Token(Protocol):
    token: str


class Credential(Protocol):
    def get_token(self, *scopes: str) -> Token: ...


class InventoryTool:
    def __init__(self, credential: Credential, endpoint: str, scope: str):
        parsed = urlsplit(endpoint)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("INVENTORY_API_URL must be an HTTPS origin without credentials.")
        if not scope.startswith("api://") or not scope.endswith("/.default"):
            raise ValueError("INVENTORY_API_SCOPE must identify the inventory Entra API.")
        self.credential = credential
        self.endpoint = endpoint.rstrip("/")
        self.scope = scope

    def get_inventory(self, sku: str) -> str:
        """Read synthetic inventory for a SKU, for example WIDGET-001, from the private AKS API."""
        if not re.fullmatch(r"[A-Z][A-Z0-9-]{0,39}", sku):
            raise ValueError("Use an uppercase SKU with letters, digits, or hyphens (max 40).")
        call_id = str(uuid.uuid4())
        token = self.credential.get_token(self.scope)
        trust = ssl.create_default_context()
        trust.load_verify_locations(cafile=Path(__file__).with_name("api-ca.pem"))
        with httpx.Client(verify=trust, timeout=15, follow_redirects=False) as client:
            response = client.get(
                f"{self.endpoint}/inventory/{sku}",
                headers={
                    "Authorization": f"Bearer {token.token}",
                    "X-Demo-Call-Id": call_id,
                },
            )
            response.raise_for_status()
            payload = response.json()
        if payload.get("sku") != sku or payload.get("call_id") != call_id:
            raise RuntimeError("The inventory API returned mismatched request evidence.")
        logger.info("inventory_lookup sku=%s call_id=%s", sku, call_id)
        return json.dumps(payload)
