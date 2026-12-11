import os
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
import auth

TENANT = "11111111-1111-4111-8111-111111111111"
AUDIENCE = "22222222-2222-4222-8222-222222222222"
CALLER = "33333333-3333-4333-8333-333333333333"


class AuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def setUp(self):
        self.environment = patch.dict(os.environ, {"TENANT_ID": TENANT, "API_CLIENT_ID": AUDIENCE})
        self.environment.start()
        self.keys = patch.object(auth, "signing_keys")
        self.mock_keys = self.keys.start()
        self.mock_keys.return_value.get_signing_key_from_jwt.return_value = SimpleNamespace(
            key=self.private_key.public_key()
        )
        self.addCleanup(self.keys.stop)
        self.addCleanup(self.environment.stop)

    def token(self, changes=None, key=None):
        now = int(time.time())
        claims = {
            "iss": f"https://login.microsoftonline.com/{TENANT}/v2.0",
            "aud": AUDIENCE,
            "tid": TENANT,
            "oid": CALLER,
            "ver": "2.0",
            "iat": now,
            "nbf": now - 1,
            "exp": now + 300,
            "roles": ["Inventory.Read"],
        }
        claims.update(changes or {})
        return "Bearer " + jwt.encode(claims, key or self.private_key, algorithm="RS256")

    def assert_rejected(self, token, status):
        with self.assertRaises(HTTPException) as result:
            auth.authorize(token)
        self.assertEqual(result.exception.status_code, status)

    def test_accepts_signed_application_token(self):
        self.assertEqual(auth.authorize(self.token()), CALLER)

    def test_rejects_missing_role(self):
        self.assert_rejected(self.token({"roles": []}), 403)

    def test_rejects_malformed_roles(self):
        self.assert_rejected(self.token({"roles": "Inventory.Read"}), 403)

    def test_rejects_delegated_token(self):
        self.assert_rejected(self.token({"scp": "Inventory.Read"}), 403)

    def test_rejects_wrong_audience(self):
        self.assert_rejected(self.token({"aud": "another-api"}), 401)

    def test_rejects_wrong_tenant(self):
        self.assert_rejected(self.token({"tid": AUDIENCE}), 401)

    def test_rejects_wrong_issuer(self):
        self.assert_rejected(self.token({"iss": "https://example.com/v2.0"}), 401)

    def test_rejects_expired_token(self):
        self.assert_rejected(self.token({"exp": int(time.time()) - 60}), 401)

    def test_rejects_bad_signature(self):
        self.assert_rejected(self.token(key=self.other_key), 401)

    def test_missing_bearer_token_is_unauthorized(self):
        self.assert_rejected(None, 401)

    def test_signing_key_outage_is_not_an_authorization_success(self):
        self.mock_keys.return_value.get_signing_key_from_jwt.side_effect = jwt.PyJWKClientConnectionError(
            "Signing key service unavailable"
        )
        self.assert_rejected(self.token(), 503)
