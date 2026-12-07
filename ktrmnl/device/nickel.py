"""Control the stock Kobo frontlight through the Nickel bridge."""

import errno
import json
import socket

SOCKET_PATH = "/var/run/k2-nickel.sock"


def _request(command, **values):
    message = json.dumps(dict(command=command, **values)) + "\n"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(4)
        connection.connect(SOCKET_PATH)
        connection.sendall(message.encode())
        with connection.makefile("rb") as stream:
            reply = stream.readline(4097)
    if len(reply) > 4096 or not reply.endswith(b"\n"):
        raise OSError("Incomplete or oversized reply from the Nickel bridge")
    result = json.loads(reply)
    if result.get("error"):
        raise OSError(result.get("errno", errno.EIO), result["error"])
    return result


def read_brightness():
    return _request("frontlight")["brightness"]


def write_brightness(percent):
    _request("set_frontlight", brightness=percent)
