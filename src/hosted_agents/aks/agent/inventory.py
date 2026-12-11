import json
import logging
import re
import ssl
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import httpx

logger = logging.getLogger(__name__)


class InventoryTool:
    def __init__(self, endpoint: str):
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
        self.endpoint = endpoint.rstrip("/")

    def get_inventory(self, sku: str) -> str:
        """Read synthetic inventory for a SKU, for example WIDGET-001, from the private AKS API."""
        if not re.fullmatch(r"[A-Z][A-Z0-9-]{0,39}", sku):
            raise ValueError("Use an uppercase SKU with letters, digits, or hyphens (max 40).")
        call_id = str(uuid.uuid4())
        trust = ssl.create_default_context()
        trust.load_verify_locations(cafile=Path(__file__).with_name("api-ca.pem"))
        with httpx.Client(verify=trust, timeout=15, follow_redirects=False) as client:
            response = client.get(
                f"{self.endpoint}/inventory/{sku}",
                headers={
                    "X-Demo-Call-Id": call_id,
                },
            )
            response.raise_for_status()
            payload = response.json()
        if payload.get("sku") != sku or payload.get("call_id") != call_id:
            raise RuntimeError("The inventory API returned mismatched request evidence.")
        logger.info("inventory_lookup sku=%s call_id=%s", sku, call_id)
        return json.dumps(payload)
