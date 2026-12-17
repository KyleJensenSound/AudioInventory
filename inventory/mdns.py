"""Answer for <name>.local on the network (multicast DNS), so browsers can use
http://audioinventory.local:<port>/ instead of an IP address that may change.

Macs, iPhones, iPads, Windows 10/11 and Linux look .local names up this way without any
setup. This is a small responder for one A record (plus an NSEC record saying there is
no IPv6 address, so devices don't wait for one). Standard library only.
"""
from __future__ import annotations

import ipaddress
import socket
import struct
import threading
import time

GROUP, PORT = "224.0.0.251", 5353
TTL = 120
T_A, T_AAAA, T_NSEC, T_ANY = 1, 28, 47, 255


def valid_name(name: str) -> bool:
    return 1 <= len(name) <= 63 and all(c.isalnum() or c == "-" for c in name) \
        and name.isascii() and not name.startswith("-") and not name.endswith("-")


def _encode(name: str) -> bytes:
    return b"".join(bytes([len(p)]) + p.encode("ascii") for p in name.split(".")) + b"\x00"


def _read_name(data: bytes, pos: int) -> tuple[str, int]:
    labels, jumped, end, hops = [], False, pos, 0
    while True:
        n = data[pos]
        if n == 0:
            pos += 1
            break
        if n & 0xC0 == 0xC0:                       # compression pointer
            if not jumped:
                end = pos + 2
            pos = ((n & 0x3F) << 8) | data[pos + 1]
            jumped, hops = True, hops + 1
            if hops > 20:
                raise ValueError("pointer loop")
            continue
        labels.append(data[pos + 1:pos + 1 + n].decode("ascii", "replace"))
        pos += n + 1
    return ".".join(labels), (end if jumped else pos)


def parse(data: bytes):
    """-> (id, is_response, questions [(name, type)], answers [(name, type, rdata)])"""
    qid, flags, qd, an, ns, ar = struct.unpack("!6H", data[:12])
    pos, questions, answers = 12, [], []
    for _ in range(qd):
        name, pos = _read_name(data, pos)
        qtype, _qclass = struct.unpack("!HH", data[pos:pos + 4])
        pos += 4
        questions.append((name.lower(), qtype))
    for _ in range(an + ns + ar):
        name, pos = _read_name(data, pos)
        rtype, _rclass, _ttl, rdlen = struct.unpack("!HHIH", data[pos:pos + 10])
        pos += 10
        answers.append((name.lower(), rtype, data[pos:pos + rdlen]))
        pos += rdlen
    return qid, bool(flags & 0x8000), questions, answers


def _record(fqdn: str, rtype: int, rdata: bytes, ttl: int, flush: bool = True) -> bytes:
    return _encode(fqdn) + struct.pack("!HHIH", rtype, 0x8001 if flush else 1, ttl, len(rdata)) + rdata


def build_response(fqdn: str, ip: str, ttl: int = TTL, qid: int = 0, question: tuple | None = None,
                   want_a: bool = True) -> bytes:
    a = _record(fqdn, T_A, socket.inet_aton(ip), ttl, flush=qid == 0)
    nsec = _record(fqdn, T_NSEC, _encode(fqdn) + b"\x00\x01\x40", ttl, flush=qid == 0)   # only A exists
    answers, extra = ([a], [nsec]) if want_a else ([nsec], [a])
    q = b""
    if question:                                    # legacy unicast replies repeat the question
        q = _encode(question[0]) + struct.pack("!HH", question[1], 1)
    head = struct.pack("!6H", qid, 0x8400, 1 if q else 0, len(answers), 0, len(extra))
    return head + q + b"".join(answers) + b"".join(extra)


def build_query(fqdn: str) -> bytes:
    return struct.pack("!6H", 0, 0, 1, 0, 0, 0) + _encode(fqdn) + struct.pack("!HH", T_A, 1)


def best_address(addresses: list[str], peer: str) -> str:
    """The local address on the same network as `peer` (longest shared prefix)."""
    try:
        p = int(ipaddress.IPv4Address(peer))
    except ValueError:
        return addresses[0]

    def shared(a: str) -> int:
        x = int(ipaddress.IPv4Address(a)) ^ p
        return 32 - x.bit_length()
    return max(addresses, key=shared)


class Responder:
    """Runs in a background thread while the web server is running."""

    def __init__(self, name: str, addresses_fn):
        self.name = name.lower()
        self.fqdn = f"{self.name}.local"
        self.addresses_fn = addresses_fn         # called each time: addresses can change
        self.sock: socket.socket | None = None
        self.thread: threading.Thread | None = None
        self.error = ""                          # why it isn't working, for the settings window
        self.conflict = ""                       # another device answering for the same name
        self._stop = threading.Event()

    def addresses(self) -> list[str]:
        return [a for a in self.addresses_fn() if not a.startswith("127.")] or ["127.0.0.1"]

    def start(self) -> bool:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                try:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except OSError:
                    pass
            s.bind(("", PORT))
        except OSError as e:
            self.error = f"Port 5353 is not available ({e.strerror or e})."
            return False
        joined = 0
        for ip in self.addresses():
            try:
                s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                             socket.inet_aton(GROUP) + socket.inet_aton(ip))
                joined += 1
            except OSError:
                pass
        if not joined:
            try:
                s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                             socket.inet_aton(GROUP) + socket.inet_aton("0.0.0.0"))
            except OSError as e:
                s.close()
                self.error = f"Could not join the multicast group ({e.strerror or e})."
                return False
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
        s.settimeout(0.5)
        self.sock = s
        self.thread = threading.Thread(target=self._run, name="mdns", daemon=True)
        self.thread.start()
        return True

    def stop(self):
        self._stop.set()
        if self.sock:
            for ip in self.addresses():
                self._multicast(build_response(self.fqdn, ip, ttl=0), ip)      # "goodbye"
            if self.thread:
                self.thread.join(timeout=2)
            self.sock.close()
            self.sock = None

    def _multicast(self, packet: bytes, via: str):
        try:
            self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(via))
        except OSError:
            pass
        try:
            self.sock.sendto(packet, (GROUP, PORT))
        except OSError:
            pass

    def _announce(self):
        for ip in self.addresses():
            self._multicast(build_response(self.fqdn, ip), ip)

    def _run(self):
        # check whether something else already uses the name, then announce ours
        for ip in self.addresses():
            self._multicast(build_query(self.fqdn), ip)
        next_announce = [time.monotonic() + 0.3, time.monotonic() + 1.5]
        while not self._stop.is_set():
            now = time.monotonic()
            if next_announce and now >= next_announce[0]:
                next_announce.pop(0)
                self._announce()
            try:
                data, (peer, port) = self.sock.recvfrom(9000)
            except socket.timeout:
                continue
            except OSError:
                if self._stop.is_set():
                    break
                continue
            try:
                self._handle(data, peer, port)
            except (ValueError, IndexError, struct.error):
                pass                                  # not a packet we understand

    def _handle(self, data: bytes, peer: str, port: int):
        qid, is_response, questions, answers = parse(data)
        mine = self.addresses()
        if is_response:
            for name, rtype, rdata in answers:
                if name == self.fqdn and rtype == T_A and len(rdata) == 4:
                    ip = socket.inet_ntoa(rdata)
                    if ip not in mine and peer not in mine:
                        self.conflict = ip
            return
        for name, qtype in questions:
            if name != self.fqdn or qtype not in (T_A, T_AAAA, T_ANY):
                continue
            ip = best_address(mine, peer)
            want_a = qtype != T_AAAA
            if port != PORT:                         # one-shot ("legacy") query: answer it directly
                self.sock.sendto(build_response(self.fqdn, ip, ttl=10, qid=qid, question=(name, qtype),
                                                want_a=want_a), (peer, port))
            else:
                self._multicast(build_response(self.fqdn, ip, want_a=want_a), ip)
