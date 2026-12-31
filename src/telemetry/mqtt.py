"""Paho 2.x MQTT 3.1.1 clients for a managed, IPv4 loopback-only broker."""
from threading import Event
from time import monotonic, sleep

import paho.mqtt.client as mqtt

from .adapters import topic
from .broker import HOST, READER, ROOT


class Connection:
    """A separate network loop for each meter and the durable subscriber."""

    def __init__(self, broker, username, journal=None):
        if (username == READER) != (journal is not None):
            raise ValueError("Only the receiver writes incoming MQTT telemetry")
        self.broker = broker
        self.username = username
        self.journal = journal
        self.ready = Event()
        self.connections = 0
        self.error = None
        subscriber = journal is not None
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=username,
                                  clean_session=not subscriber, protocol=mqtt.MQTTv311,
                                  reconnect_on_failure=True, manual_ack=subscriber)
        self.client.max_inflight_messages_set(20)
        self.client.max_queued_messages_set(128)
        self.client.reconnect_delay_set(min_delay=1, max_delay=5)
        broker.authenticate(self.client, username)
        self.client.on_connect = self._connect
        self.client.on_disconnect = self._disconnect
        if subscriber:
            self.client.on_subscribe = self._subscribed
            self.client.on_message = self._message

    def _connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            self.error = "Local MQTT connection refused"
            return
        self.connections += 1
        if self.journal is None:
            self.ready.set()
        else:
            rc, _ = client.subscribe([(ROOT + "/v1/+/reading", 1), (ROOT + "/v1/+/heartbeat", 1)])
            if rc != mqtt.MQTT_ERR_SUCCESS:
                self.error = "Unable to subscribe"

    def _subscribed(self, client, userdata, mid, reason_codes, properties):
        if len(reason_codes) != 2 or any(code.value != 1 for code in reason_codes):
            self.error = "Telemetry subscription denied or downgraded"
        else:
            self.ready.set()

    def _disconnect(self, client, userdata, flags, reason_code, properties):
        self.ready.clear()

    def _message(self, client, userdata, message):
        try:
            self.journal.receive(message.topic, message.payload, qos=message.qos, retained=message.retain)
        except Exception:
            # Storage/clock failures must leave the QoS 1 delivery unacknowledged.
            self.error = "Telemetry transaction failed"
            self.ready.clear()
            client.disconnect()
            return
        if message.qos == 1:
            client.ack(message.mid, 1)

    def start(self):
        self.client.connect_async(HOST, self.broker.port, keepalive=10)
        self.client.loop_start()
        return self

    def check(self):
        if self.error:
            raise RuntimeError(self.error)

    def wait(self, timeout=12):
        deadline = monotonic() + timeout
        while not self.ready.is_set():
            self.check()
            if monotonic() >= deadline:
                raise TimeoutError("MQTT readiness timed out")
            sleep(.01)
        self.check()

    def publish(self, packet):
        """Allow safe retries on disconnect. A PUBACK is only broker acceptance."""
        self.check()
        if packet.identity.device_id != self.username or self.journal is not None:
            raise ValueError("Wrong publisher")
        if not self.ready.is_set():
            return False
        info = self.client.publish(topic(ROOT, self.username, packet.kind), packet.encode(),
                                   qos=1, retain=False)
        return info.rc == mqtt.MQTT_ERR_SUCCESS

    def close(self):
        self.client.disconnect()
        self.client.loop_stop()
        self.ready.clear()
