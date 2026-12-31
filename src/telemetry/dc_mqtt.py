"""One authenticated ESP32 receiver per private broker. Never opens a listener."""
import argparse
from contextlib import closing
from ipaddress import ip_address, ip_network
import os
from time import sleep

import paho.mqtt.client as mqtt

from .adapters import topic
from .broker import READER, ROOT
from .dc import DcJournal, database
from .mqtt import Connection


class PrivateBroker:
    """Use an IP subjectAltName and a private CA. No cleartext or public fallback."""

    def __init__(self, host, port, ca):
        ip = ip_address(host)
        if (not 1 <= port <= 65535 or
                not any(ip in ip_network(cidr) for cidr in
                        ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))):
            raise ValueError("Use an isolated private IPv4 broker")
        self.host, self.port, self.ca = str(ip), port, ca

    def authenticate(self, client, username):
        password = os.getenv("GRIDGUARD_DC_READER_PASSWORD")
        if username != READER or not password or not self.ca:
            raise ValueError("Set the private receiver credential and CA")
        client.tls_set(ca_certs=self.ca)
        client.username_pw_set(READER, password)


class DcLink(Connection):
    """Acknowledge receiver commits on one device-scoped topic."""

    def __init__(self, broker, journal):
        super().__init__(broker, READER, journal)
        self.receipt_topic = topic(ROOT, journal.device, "receipt")

    def _connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            self.error = "DC receiver connection refused"
            return
        self.connections += 1
        routes = [(topic(ROOT, self.journal.device, k), 1) for k in ("reading", "heartbeat")]
        if client.subscribe(routes)[0] != mqtt.MQTT_ERR_SUCCESS:
            self.error = "DC subscription failed"

    def _message(self, client, userdata, message):
        try:
            _, receipt = self.journal.receive(message.topic, message.payload, qos=message.qos,
                                              retained=message.retain)
        except Exception:
            self.error = "DC storage transaction failed"
            self.ready.clear()
            client.disconnect()
            return
        # If publishing the receipt fails, a device retry will receive the same receipt.
        if receipt is not None:
            client.publish(self.receipt_topic, receipt, qos=1, retain=False)
        if message.qos == 1:
            client.ack(message.mid, 1)

    def start(self):
        self.client.connect_async(self.broker.host, self.broker.port, keepalive=15)
        self.client.loop_start()
        return self


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=8883)
    parser.add_argument("--ca", required=True)
    parser.add_argument("--mode", choices=("mock", "ina219"), required=True)
    parser.add_argument("--device", required=True)
    args = parser.parse_args()
    mock = args.mode == "mock"
    broker = PrivateBroker(args.host, args.port, args.ca)
    with closing(DcJournal(database(args.device, mock), args.device, mock=mock)) as journal:
        with closing(DcLink(broker, journal).start()) as link:
            link.wait()
            print("Private DC subscription ready.", flush=True)
            while True:
                link.check()
                journal.advance()
                sleep(.25)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
