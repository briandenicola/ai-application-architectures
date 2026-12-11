"""Exercise an already-deployed agent. Task supplies its endpoint and release."""

import os
import sys
import time
import uuid

import httpx
from azure.core.exceptions import AzureError
from azure.identity import AzureCliCredential


def response_text(response):
    if response.get("status") != "completed":
        raise RuntimeError(f"Invocation did not complete successfully: {response.get('status')}.")
    text = "\n".join(
        part["text"]
        for item in response.get("output", [])
        if item.get("type") == "message" and item.get("role") == "assistant"
        for part in item.get("content", [])
        if part.get("type") == "output_text"
    )
    if not text.strip():
        raise RuntimeError("Invocation completed without assistant text.")
    return text


def wait_version(client, agent, version, image):
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        response = client.get(f"/agents/{agent}/versions/{version}")
        response.raise_for_status()
        result = response.json()
        status = result["status"]
        if status == "active":
            if result["definition"]["container_configuration"]["image"] != image:
                raise RuntimeError("The active version does not match the Terraform image digest.")
            return
        if status != "creating":
            raise RuntimeError(f"Agent version cannot serve requests: {status}.")
        time.sleep(10)
    raise TimeoutError("The agent version did not become active within 15 minutes.")


def ask(client, agent, version, question):
    session_id = str(uuid.uuid4())
    response = client.post(f"/agents/{agent}/endpoint/sessions", json={
        "agent_session_id": session_id,
        "version_indicator": {"type": "version_ref", "agent_version": version},
    })
    response.raise_for_status()
    response = client.post(f"/agents/{agent}/endpoint/protocols/openai/responses", json={
        "input": question, "stream": False, "agent_session_id": session_id,
    })
    response.raise_for_status()
    result = response.json()
    if result.get("agent_session_id") != session_id:
        raise RuntimeError("The response did not confirm the requested session.")
    text = response_text(result)
    print(f"Version: {version}  Session: {session_id}")
    print(text)
    return result


def main():
    endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"].rstrip("/")
    agent = os.environ["AGENT_NAME"]
    version = os.environ["AGENT_VERSION"]
    image = os.environ["AGENT_IMAGE"]
    question = os.environ.get("DEMO_QUESTION") or "How many WIDGET-001 units do we have?"
    with AzureCliCredential() as credential:
        token = credential.get_token("https://ai.azure.com/.default")
        with httpx.Client(
            base_url=endpoint,
            headers={"Authorization": f"Bearer {token.token}"},
            params={"api-version": "v1"},
            timeout=300,
        ) as client:
            wait_version(client, agent, version, image)
            ask(client, agent, version, question)


if __name__ == "__main__":
    try:
        main()
    except (AzureError, httpx.HTTPError, KeyError, ValueError, RuntimeError, TimeoutError) as error:
        print(f"Agent demo failed: {error}", file=sys.stderr)
        sys.exit(1)
