"""Outbound service contracts of the IAM application layer.

They decouple the use cases from the concrete technology, which lives in the
infrastructure layer.
"""

from typing import Protocol

from iam.domain.entities import GalleryDevice
from iam.domain.value_objects import AuthenticatedUser, DeviceType


class TokenVerifier(Protocol):
    """Verifies the access tokens issued by the StorePulse REST API."""

    def verify(self, access_token: str) -> AuthenticatedUser | None:
        """Return the user the token identifies, or ``None`` when it is not valid."""
        ...


class GalleryDeviceClient(Protocol):
    """Reads the gallery devices from the StorePulse REST API and reports the detected nodes."""

    def fetch_devices(self) -> list[GalleryDevice] | None:
        """Return the IoT devices of the gallery, or ``None`` when the REST API cannot be reached."""
        ...

    def report_detection(self, device_id: str, device_type: DeviceType | None) -> bool:
        """Report a node that waits for the administrator; ``True`` when the REST API received it."""
        ...
