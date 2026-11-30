"""Peewee ORM models of the IAM bounded context.

Define the ``devices`` table of the :class:`~iam.domain.entities.Device`
aggregate roots, and the ``gallery_devices`` and ``detected_nodes`` tables of
the nodes accepted with the gallery node key. They belong to the
infrastructure layer: the domain and application layers reach them only
through the repositories.
"""

from peewee import BooleanField, CharField, DateTimeField, IntegerField, Model

from shared.infrastructure.database import db


class Device(Model):
    """ORM mapping of the ``devices`` table.

    Each row is a registered ESP32 node and the one-way verifier of its API key.
    Moments are stored as naive UTC values; the repository adds the timezone
    back when it rebuilds the aggregate.

    Attributes:
        device_id (CharField): Natural primary key, the hardware identifier.
        device_type (CharField): Function of the node (``DeviceType`` value).
        platform_device_id (IntegerField): Identifier of the IoT device in the
            REST API; two nodes never share it.
        credential_verifier (CharField): Salted, one-way verifier of the API key.
        created_at (DateTimeField): UTC moment of the registration.
        revoked_at (DateTimeField): UTC moment of the revocation, or ``None``.
    """

    device_id = CharField(primary_key=True, max_length=64)
    device_type = CharField(max_length=32)
    platform_device_id = IntegerField(unique=True)
    credential_verifier = CharField()
    created_at = DateTimeField()
    revoked_at = DateTimeField(null=True)

    class Meta:
        """Peewee metadata: binds the model to the shared database and names the table."""

        database = db
        table_name = "devices"


class GalleryDeviceModel(Model):
    """ORM mapping of the ``gallery_devices`` table: IoT devices of the gallery in the REST API.

    Attributes:
        device_id (CharField): Serial number in upper case, primary key.
        platform_device_id (IntegerField): Identifier of the IoT device in the REST API.
        active (BooleanField): Whether the administrator keeps it active.
    """

    device_id = CharField(primary_key=True, max_length=64)
    platform_device_id = IntegerField(unique=True)
    active = BooleanField()

    class Meta:
        """Peewee metadata: binds the model to the shared database and names the table."""

        database = db
        table_name = "gallery_devices"


class DetectedNodeModel(Model):
    """ORM mapping of the ``detected_nodes`` table: nodes waiting for the administrator.

    Attributes:
        device_id (CharField): Serial number in upper case, primary key.
        device_type (CharField): Function the node reports (``DeviceType`` value), or ``None``.
        detected_at (DateTimeField): UTC moment of the last detection, stored naive.
    """

    device_id = CharField(primary_key=True, max_length=64)
    device_type = CharField(max_length=32, null=True)
    detected_at = DateTimeField()

    class Meta:
        """Peewee metadata: binds the model to the shared database and names the table."""

        database = db
        table_name = "detected_nodes"
