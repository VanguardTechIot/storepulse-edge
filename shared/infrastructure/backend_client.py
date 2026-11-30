"""HTTP client of the StorePulse REST API, shared by the bounded contexts that synchronize with it."""

import logging
import os

import requests

_logger = logging.getLogger(__name__)


class BackendClient:
    """Calls the REST API with the key of this edge gateway.

    The key comes from ``BACKEND_EDGE_KEY`` and never expires, so the edge
    gateway keeps synchronizing without the access token of a user.
    """

    TIMEOUT_SECONDS = 5
    EDGE_KEY_HEADER = "X-Edge-Key"

    def __init__(self):
        self.base_url = os.getenv("BACKEND_API_URL", "http://localhost:8080/api/v1").rstrip("/")
        self.edge_key = os.getenv("BACKEND_EDGE_KEY", "").strip()

    def _headers(self):
        headers = {"Content-Type": "application/json"}
        if self.edge_key:
            headers[self.EDGE_KEY_HEADER] = self.edge_key
        return headers

    def get(self, path):
        try:
            response = requests.get(f"{self.base_url}{path}", headers=self._headers(), timeout=self.TIMEOUT_SECONDS)
        except requests.RequestException:
            return None
        self._warn_if_rejected(response, path)
        return response.json() if response.status_code == 200 else None

    def post(self, path, payload):
        try:
            response = requests.post(f"{self.base_url}{path}", json=payload, headers=self._headers(),
                                     timeout=self.TIMEOUT_SECONDS)
        except requests.RequestException:
            return None
        self._warn_if_rejected(response, path)
        return response.status_code

    @staticmethod
    def _warn_if_rejected(response, path):
        """Log when the REST API does not accept the edge key, the usual cause of a stopped synchronization."""
        if response.status_code in (401, 403):
            _logger.warning("REST API answered %s to %s: check BACKEND_EDGE_KEY", response.status_code, path)
