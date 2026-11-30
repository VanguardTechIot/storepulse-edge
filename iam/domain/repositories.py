"""Repository abstractions of the IAM bounded context."""

from typing import Protocol

from iam.domain.entities import DetectedNode, Device, GalleryDevice


class DeviceRepository(Protocol):
    """Persistence contract of the registered devices."""

    def find_by_device_id(self, device_id: str) -> Device | None:
        """Load a device by its identifier, or ``None`` when it is not registered."""
        ...

    def find_by_platform_device_id(self, platform_device_id: int) -> Device | None:
        """Load the device linked to an IoT device of the REST API, or ``None``."""
        ...

    def find_all(self) -> list[Device]:
        """Load every registered device, the most recent first."""
        ...

    def save(self, device: Device) -> Device:
        """Persist the current state of a device."""
        ...


class GalleryDeviceRepository(Protocol):
    """Persistence contract of the gallery devices downloaded from the REST API."""

    def find_by_device_id(self, device_id: str) -> GalleryDevice | None:
        """Load a gallery device by its serial number, or ``None``."""
        ...

    def replace_all(self, devices: list[GalleryDevice]) -> None:
        """Replace the stored devices with the latest list of the REST API."""
        ...


class DetectedNodeRepository(Protocol):
    """Persistence contract of the nodes that wait for the administrator."""

    def find_by_device_id(self, device_id: str) -> DetectedNode | None:
        """Load a detected node by its serial number, or ``None``."""
        ...

    def find_all(self) -> list[DetectedNode]:
        """Load every detected node."""
        ...

    def save(self, node: DetectedNode) -> DetectedNode:
        """Insert or update a detected node."""
        ...

    def delete(self, device_id: str) -> None:
        """Forget a detected node, once it is a gallery device."""
        ...
