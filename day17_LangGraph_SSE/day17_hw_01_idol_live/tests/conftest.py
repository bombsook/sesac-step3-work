import socket
import sys
from pathlib import Path

import pytest

# Allow running these tests from either the assignment or the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(autouse=True)
def windows_test_socketpair(monkeypatch):
    # Isolate this PC's intermittent IPv4 WinError 10014 in tests only.
    if sys.platform == "win32":
        original = socket.socketpair

        def ipv6_socketpair(family=socket.AF_INET6, type=socket.SOCK_STREAM, proto=0):
            return original(family, type, proto)

        monkeypatch.setattr(socket, "socketpair", ipv6_socketpair)
