"""Application services of the IAM bounded context.

They coordinate the IAM use cases by loading and persisting aggregates and
invoking their domain behavior. Domain invariants stay inside the aggregates
and value objects.
"""

import hmac
import os
from datetime import UTC, datetime

from iam.application.errors import (
    DeviceAlreadyRegistered,
    DeviceNotFound,
    UserAuthenticationRequired,
    UserNotAuthorized,
)
from iam.application.outbound_services import GalleryDeviceClient, TokenVerifier
from iam.domain.entities import DetectedNode, Device, GalleryDevice
from iam.domain.repositories import DetectedNodeRepository, DeviceRepository, GalleryDeviceRepository
from iam.domain.value_objects import AuthenticatedUser, DeviceType
from iam.infrastructure.clients import BackendGalleryDeviceClient
from iam.infrastructure.repositories import DetectedNodeRepository as DetectedNodeRepositoryImpl
from iam.infrastructure.repositories import DeviceRepository as DeviceRepositoryImpl
from iam.infrastructure.repositories import GalleryDeviceRepository as GalleryDeviceRepositoryImpl


class DeviceApplicationService:
    """Use cases of the embedded services: authentication and device lifecycle.

    Authentication is open to every node. Registration, key rotation and
    revocation are reserved to the gallery administrator.
    """

    def __init__(self, device_repository: DeviceRepository | None = None):
        """Initialise the service with its repository."""
        self.device_repository = device_repository or DeviceRepositoryImpl()

    def authenticate_device(self, device_id: str, api_key: str) -> Device | None:
        """Check the credentials of a node (MS-02).

        Args:
            device_id: Hardware identifier of the node.
            api_key: API key presented by the node.

        Returns:
            The device when it is registered, active and the key matches;
            otherwise ``None``. Other bounded contexts use the returned device
            to know which kind of node is sending data.
        """
        device = self.device_repository.find_by_device_id(device_id)
        return device if device is not None and device.authenticate(api_key) else None

    def register_device(
        self,
        device_id: str,
        device_type: DeviceType,
        platform_device_id: int,
        operator: AuthenticatedUser,
    ) -> tuple[Device, str]:
        """Register a node, link it to its IoT device in the REST API and issue its API key.

        Args:
            device_id: Hardware identifier of the node, its serial number in the REST API.
            device_type: Function of the node.
            platform_device_id: Identifier of the IoT device in the REST API.
            operator: User who registers the node.

        Returns:
            The registered device and its plain API key, shown only once.

        Raises:
            UserNotAuthorized: The operator is not a gallery administrator.
            DeviceAlreadyRegistered: The hardware identifier is already in use, or
                another node is already linked to the IoT device.
            ValueError: An identifier is not valid.
        """
        self._require_device_manager(operator)
        if self.device_repository.find_by_device_id(device_id.strip()) is not None:
            raise DeviceAlreadyRegistered("Device is already registered")
        if self.device_repository.find_by_platform_device_id(platform_device_id) is not None:
            raise DeviceAlreadyRegistered("Another device is already linked to that platform device")
        device, api_key = Device.register(device_id, device_type, platform_device_id)
        return self.device_repository.save(device), api_key

    def list_devices(self, operator: AuthenticatedUser) -> list[Device]:
        """Return every registered device, the most recent first.

        Raises:
            UserNotAuthorized: The operator is not a gallery administrator.
        """
        self._require_device_manager(operator)
        return self.device_repository.find_all()

    def rotate_api_key(self, device_id: str, operator: AuthenticatedUser) -> tuple[Device, str]:
        """Replace the API key of an active device (SP-06).

        Returns:
            The device and its new plain API key, shown only once.

        Raises:
            UserNotAuthorized: The operator is not a gallery administrator.
            DeviceNotFound: The device is not registered.
            DeviceRevoked: The device was revoked.
        """
        self._require_device_manager(operator)
        device, api_key = self._find_device(device_id).rotate_api_key()
        return self.device_repository.save(device), api_key

    def revoke_device(self, device_id: str, operator: AuthenticatedUser) -> Device:
        """Withdraw the access of a device permanently.

        Raises:
            UserNotAuthorized: The operator is not a gallery administrator.
            DeviceNotFound: The device is not registered.
            DeviceRevoked: The device was already revoked.
        """
        self._require_device_manager(operator)
        return self.device_repository.save(self._find_device(device_id).revoke())

    def _find_device(self, device_id: str) -> Device:
        """Load a registered device.

        Raises:
            DeviceNotFound: No device is registered with the identifier.
        """
        device = self.device_repository.find_by_device_id(device_id)
        if device is None:
            raise DeviceNotFound("Device not found")
        return device

    @staticmethod
    def _require_device_manager(operator: AuthenticatedUser) -> None:
        """Allow the operation only to the gallery administrator.

        Raises:
            UserNotAuthorized: The operator cannot manage devices.
        """
        if not operator.can_manage_devices():
            raise UserNotAuthorized("Only the gallery administrator manages devices")


class GalleryDeviceApplicationService:
    """Use cases of the nodes that present the gallery node key.

    Every node of the gallery is flashed with the same key (``EDGE_NODE_KEY``)
    and identifies itself with its serial number. A node is accepted once the
    administrator registers that serial number in a stand from the web
    application; until then it is reported to the REST API as detected.
    """

    def __init__(
        self,
        gallery_device_repository: GalleryDeviceRepository | None = None,
        detected_node_repository: DetectedNodeRepository | None = None,
        client: GalleryDeviceClient | None = None,
        node_key: str | None = None,
    ):
        """Initialise the service with its repositories, its client and the gallery node key."""
        self.gallery_device_repository = gallery_device_repository or GalleryDeviceRepositoryImpl()
        self.detected_node_repository = detected_node_repository or DetectedNodeRepositoryImpl()
        self.client = client or BackendGalleryDeviceClient()
        self.node_key = (os.getenv("EDGE_NODE_KEY", "") if node_key is None else node_key).strip()

    def is_node_key(self, api_key: str | None) -> bool:
        """Compare a presented key with the gallery node key in constant time."""
        return (bool(self.node_key) and isinstance(api_key, str)
                and hmac.compare_digest(api_key.encode("utf-8"), self.node_key.encode("utf-8")))

    def authenticate_device(self, device_id: str, api_key: str,
                            device_type: DeviceType | None = None) -> GalleryDevice | None:
        """Accept a node with the gallery node key and the serial number of an active gallery device.

        A node that presents the key but is not a gallery device yet is kept
        as detected. The REST API hears about it at once the first time, or
        when the node tells its type; afterwards the synchronization reports it.

        Returns:
            The gallery device, or ``None`` when the node is not accepted.
        """
        if not self.is_node_key(api_key):
            return None
        device = self.gallery_device_repository.find_by_device_id(device_id)
        if device is not None:
            return device if device.active else None
        known = self.detected_node_repository.find_by_device_id(device_id)
        node = self.detected_node_repository.save(DetectedNode(
            device_id, device_type or (known.device_type if known else None), datetime.now(UTC)))
        if known is None or (device_type is not None and device_type != known.device_type):
            self.client.report_detection(node.device_id, node.device_type)
        return None

    def synchronize(self) -> bool:
        """Download the gallery devices and report again the nodes that still wait.

        Returns:
            ``False`` when the REST API could not be reached; the stored
            devices are kept, so the gallery keeps working offline.
        """
        devices = self.client.fetch_devices()
        if devices is None:
            return False
        self.gallery_device_repository.replace_all(devices)
        registered = {device.device_id for device in devices}
        for node in self.detected_node_repository.find_all():
            if node.device_id in registered:
                self.detected_node_repository.delete(node.device_id)
            else:
                self.client.report_detection(node.device_id, node.device_type)
        return True


class UserAuthenticationService:
    """Use case of the users: recognise the access token issued by the REST API.

    The token is verified locally with the signing key shared with the REST
    API, so it works without internet. The trade-off is that a disabled account
    keeps access until its token expires.
    """

    def __init__(self, token_verifier: TokenVerifier):
        """Initialise the service with the verifier of access tokens."""
        self._token_verifier = token_verifier

    def authenticate_user(self, access_token: str | None) -> AuthenticatedUser:
        """Return the user the access token identifies.

        Raises:
            UserAuthenticationRequired: The token is missing or not valid.
        """
        user = self._token_verifier.verify(access_token) if access_token else None
        if user is None:
            raise UserAuthenticationRequired("A valid access token is required")
        return user
