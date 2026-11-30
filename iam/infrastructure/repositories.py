"""Repository implementations of the IAM bounded context."""

from datetime import UTC, datetime

from iam.domain.credentials import ApiCredential
from iam.domain.entities import DetectedNode, Device, GalleryDevice, normalize_serial_number
from iam.domain.value_objects import DeviceType
from iam.infrastructure.models import DetectedNodeModel, GalleryDeviceModel
from iam.infrastructure.models import Device as DeviceModel


class DeviceRepository:
    """Persist and rebuild IAM device aggregates."""

    def find_by_device_id(self, device_id: str) -> Device | None:
        """Load a device by its identifier, without comparing credentials in SQL."""
        row = DeviceModel.get_or_none(DeviceModel.device_id == device_id)
        return None if row is None else self._to_entity(row)

    def find_by_platform_device_id(self, platform_device_id: int) -> Device | None:
        """Load the node linked to an IoT device of the REST API, if any."""
        row = DeviceModel.get_or_none(DeviceModel.platform_device_id == platform_device_id)
        return None if row is None else self._to_entity(row)

    def find_all(self) -> list[Device]:
        """Load every registered device, the most recent first."""
        query = DeviceModel.select().order_by(DeviceModel.created_at.desc())
        return [self._to_entity(row) for row in query]

    def save(self, device: Device) -> Device:
        """Insert or update the persisted state of the aggregate."""
        values = {
            "device_type": device.device_type.value,
            "platform_device_id": device.platform_device_id,
            "credential_verifier": device.credential.encode(),
            "created_at": _to_naive_utc(device.created_at),
            "revoked_at": _to_naive_utc(device.revoked_at),
        }
        with DeviceModel._meta.database.atomic():
            if DeviceModel.get_or_none(DeviceModel.device_id == device.device_id) is None:
                DeviceModel.create(device_id=device.device_id, **values)
            else:
                DeviceModel.update(**values).where(DeviceModel.device_id == device.device_id).execute()
        return device

    @staticmethod
    def _to_entity(row: DeviceModel) -> Device:
        """Rebuild the aggregate from its row, restoring the UTC timezone.

        Raises:
            ValueError: The row holds an invalid identifier, type or verifier.
        """
        return Device(
            row.device_id,
            DeviceType(row.device_type),
            row.platform_device_id,
            ApiCredential.from_encoded(row.credential_verifier),
            _to_aware_utc(row.created_at),
            _to_aware_utc(row.revoked_at),
        )


class GalleryDeviceRepository:
    """Persist the gallery devices downloaded from the REST API."""

    def find_by_device_id(self, device_id: str) -> GalleryDevice | None:
        """Load a gallery device by its serial number, in any letter case."""
        row = GalleryDeviceModel.get_or_none(GalleryDeviceModel.device_id == normalize_serial_number(device_id))
        return None if row is None else GalleryDevice(row.device_id, row.platform_device_id, row.active)

    def replace_all(self, devices: list[GalleryDevice]) -> None:
        """Replace the stored devices in one transaction."""
        with GalleryDeviceModel._meta.database.atomic():
            GalleryDeviceModel.delete().execute()
            for device in devices:
                GalleryDeviceModel.create(device_id=device.device_id,
                                          platform_device_id=device.platform_device_id,
                                          active=device.active)


class DetectedNodeRepository:
    """Persist the nodes that wait for the administrator."""

    def find_by_device_id(self, device_id: str) -> DetectedNode | None:
        """Load a detected node by its serial number, in any letter case."""
        row = DetectedNodeModel.get_or_none(DetectedNodeModel.device_id == normalize_serial_number(device_id))
        return None if row is None else self._to_entity(row)

    def find_all(self) -> list[DetectedNode]:
        """Load every detected node, the most recent first."""
        query = DetectedNodeModel.select().order_by(DetectedNodeModel.detected_at.desc())
        return [self._to_entity(row) for row in query]

    def save(self, node: DetectedNode) -> DetectedNode:
        """Insert or update a detected node."""
        DetectedNodeModel.insert(device_id=node.device_id,
                                 device_type=node.device_type.value if node.device_type else None,
                                 detected_at=_to_naive_utc(node.detected_at)).on_conflict_replace().execute()
        return node

    def delete(self, device_id: str) -> None:
        """Forget a detected node."""
        DetectedNodeModel.delete().where(DetectedNodeModel.device_id == normalize_serial_number(device_id)).execute()

    @staticmethod
    def _to_entity(row: DetectedNodeModel) -> DetectedNode:
        """Rebuild a detected node from its row, restoring the UTC timezone."""
        device_type = DeviceType(row.device_type) if row.device_type else None
        return DetectedNode(row.device_id, device_type, _to_aware_utc(row.detected_at))


def _to_naive_utc(value: datetime | None) -> datetime | None:
    """Drop the timezone of a UTC moment so SQLite stores a format Peewee reads back."""
    return None if value is None else value.astimezone(UTC).replace(tzinfo=None)


def _to_aware_utc(value: datetime | None) -> datetime | None:
    """Mark a stored naive moment as UTC."""
    return None if value is None else value.replace(tzinfo=UTC)
