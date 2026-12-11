import json
import logging
import os
import re
import uuid
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException

from auth import authorize

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
app = FastAPI(title="Synthetic AKS inventory", docs_url=None, redoc_url=None, openapi_url=None)

INVENTORY = {
    "WIDGET-001": {"quantity": 17, "warehouse": "Seattle-demo"},
    "WIDGET-002": {"quantity": 0, "warehouse": "Chicago-demo"},
    "GADGET-001": {"quantity": 42, "warehouse": "Austin-demo"},
}


@app.get("/healthz")
def health():
    return {"status": "ok"}


@app.get("/inventory/{sku}")
def inventory(
    sku: str,
    authorization: Annotated[str | None, Header()] = None,
    x_demo_call_id: Annotated[str | None, Header()] = None,
):
    caller = authorize(authorization)
    if not re.fullmatch(r"[A-Z][A-Z0-9-]{0,39}", sku):
        raise HTTPException(400, "Invalid SKU.")
    if sku not in INVENTORY:
        raise HTTPException(404, "Synthetic SKU not found.")
    try:
        call_id = str(uuid.UUID(x_demo_call_id)) if x_demo_call_id else str(uuid.uuid4())
    except ValueError as exc:
        raise HTTPException(400, "X-Demo-Call-Id must be a UUID.") from exc
    result = {
        "sku": sku,
        **INVENTORY[sku],
        "synthetic": True,
        "api_pod": os.environ["POD_NAME"],
        "caller_object_id": caller,
        "call_id": call_id,
    }
    logger.info("inventory_read %s", json.dumps(result))
    return result
