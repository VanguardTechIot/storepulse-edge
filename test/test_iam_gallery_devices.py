"""Tests of the nodes accepted with the gallery node key."""

import unittest
from datetime import UTC, datetime

from iam.application.services import GalleryDeviceApplicationService
from iam.domain.entities import DetectedNode, GalleryDevice
from iam.domain.value_objects import DeviceType

NODE_KEY = "gallery-node-key-0123456789abcdef"


class InMemoryGalleryDeviceRepository:
    def __init__(self, devices=None):
        self.devices = {device.device_id: device for device in devices or []}

    def find_by_device_id(self, device_id):
        return self.devices.get(device_id.strip().upper())

    def replace_all(self, devices):
        self.devices = {device.device_id: device for device in devices}


class InMemoryDetectedNodeRepository:
    def __init__(self):
        self.nodes = {}

    def find_by_device_id(self, device_id):
        return self.nodes.get(device_id.strip().upper())

    def find_all(self):
        return list(self.nodes.values())

    def save(self, node):
        self.nodes[node.device_id] = node
        return node

    def delete(self, device_id):
        self.nodes.pop(device_id.strip().upper(), None)


class FakeGalleryDeviceClient:
    def __init__(self, devices=None):
        self.devices = devices
        self.reports = []

    def fetch_devices(self):
        return self.devices

    def report_detection(self, device_id, device_type):
        self.reports.append((device_id, device_type))
        return True


class GalleryDeviceApplicationServiceTest(unittest.TestCase):
    def service(self, devices=None, client=None):
        self.devices = InMemoryGalleryDeviceRepository(devices)
        self.detected = InMemoryDetectedNodeRepository()
        self.client = client or FakeGalleryDeviceClient()
        return GalleryDeviceApplicationService(self.devices, self.detected, self.client, NODE_KEY)

    def test_accepts_a_registered_serial_number_in_any_letter_case(self) -> None:
        service = self.service([GalleryDevice("SP-SMK-B09", 8, True)])

        device = service.authenticate_device("sp-smk-b09", NODE_KEY)

        self.assertEqual(8, device.platform_device_id)

    def test_rejects_a_wrong_key_without_reporting_the_node(self) -> None:
        service = self.service([GalleryDevice("SP-SMK-B09", 8, True)])

        self.assertIsNone(service.authenticate_device("SP-SMK-B09", "another-key", DeviceType.SMOKE_NODE))
        self.assertEqual([], self.client.reports)

    def test_rejects_a_device_the_administrator_deactivated(self) -> None:
        service = self.service([GalleryDevice("SP-SMK-B09", 8, False)])

        self.assertIsNone(service.authenticate_device("SP-SMK-B09", NODE_KEY))

    def test_reports_an_unknown_node_and_keeps_it_as_detected(self) -> None:
        service = self.service()

        self.assertIsNone(service.authenticate_device("sp-con-c07", NODE_KEY, DeviceType.CONSUMPTION_NODE))

        self.assertEqual([("SP-CON-C07", DeviceType.CONSUMPTION_NODE)], self.client.reports)
        self.assertEqual(["SP-CON-C07"], [node.device_id for node in self.detected.find_all()])

    def test_telemetry_of_a_waiting_node_keeps_its_type_and_does_not_report_it_again(self) -> None:
        service = self.service()
        service.authenticate_device("SP-CON-C07", NODE_KEY, DeviceType.CONSUMPTION_NODE)

        self.assertIsNone(service.authenticate_device("SP-CON-C07", NODE_KEY))

        self.assertEqual(DeviceType.CONSUMPTION_NODE, self.detected.find_by_device_id("SP-CON-C07").device_type)
        self.assertEqual(1, len(self.client.reports))

    def test_reports_a_node_whose_firmware_does_not_send_its_type(self) -> None:
        service = self.service()

        service.authenticate_device("SP-INT-C04", NODE_KEY)

        self.assertEqual([("SP-INT-C04", None)], self.client.reports)

    def test_synchronization_forgets_the_nodes_the_administrator_registered(self) -> None:
        client = FakeGalleryDeviceClient([GalleryDevice("SP-CON-C07", 9, True)])
        service = self.service(client=client)
        self.detected.save(DetectedNode("SP-CON-C07", DeviceType.CONSUMPTION_NODE, datetime.now(UTC)))
        self.detected.save(DetectedNode("SP-INT-C04", DeviceType.INTRUSION_NODE, datetime.now(UTC)))

        self.assertTrue(service.synchronize())

        self.assertEqual(9, service.authenticate_device("SP-CON-C07", NODE_KEY).platform_device_id)
        self.assertEqual(["SP-INT-C04"], [node.device_id for node in self.detected.find_all()])
        self.assertEqual([("SP-INT-C04", DeviceType.INTRUSION_NODE)], client.reports)

    def test_synchronization_keeps_the_stored_devices_when_the_platform_is_offline(self) -> None:
        service = self.service([GalleryDevice("SP-SMK-B09", 8, True)])

        self.assertFalse(service.synchronize())
        self.assertIsNotNone(service.authenticate_device("SP-SMK-B09", NODE_KEY))


if __name__ == "__main__":
    unittest.main()
