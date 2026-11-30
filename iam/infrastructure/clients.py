"""HTTP client of the IAM bounded context for the StorePulse REST API."""

from iam.domain.entities import GalleryDevice
from iam.domain.value_objects import DeviceType
from shared.infrastructure.backend_client import BackendClient


class BackendGalleryDeviceClient:
    """``GalleryDeviceClient`` over the REST API, authenticated with the key of the edge gateway."""

    def __init__(self, backend_client: BackendClient | None = None):
        self.backend_client = backend_client or BackendClient()

    def fetch_devices(self) -> list[GalleryDevice] | None:
        """Read ``GET /iot-devices/edge-catalog``; ``None`` when it fails or answers something else."""
        resources = self.backend_client.get("/iot-devices/edge-catalog")
        if not isinstance(resources, list):
            return None
        try:
            return [GalleryDevice(resource["serialNumber"], int(resource["id"]), resource.get("status") == "ACTIVE")
                    for resource in resources]
        except (KeyError, TypeError, ValueError):
            return None

    def report_detection(self, device_id: str, device_type: DeviceType | None) -> bool:
        """Send ``POST /detected-iot-devices``; 202 means pending and 204 that it is already registered."""
        payload = {"serialNumber": device_id}
        if device_type is not None:
            payload["type"] = device_type.value
        return self.backend_client.post("/detected-iot-devices", payload) in (202, 204)
