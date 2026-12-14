import random
import socket
import sys

import config
import protocol

host = sys.argv[1] if len(sys.argv) > 1 else config.CLIENT_CONNECT_HOST
port = int(sys.argv[2]) if len(sys.argv) > 2 else config.PORT

sock = socket.create_connection((host, port))


def request(message: str) -> str:
    sock.sendall(protocol.frame_message(message))
    return protocol.recv_line(sock)


print(request(f"LOGIN|mismatch_demo_{random.randint(100, 999)}"))

data = b"hello world"
wrong_hash = "0" * 64
print(f"Sending {len(data)} bytes with a deliberately wrong SHA-256")
print(request(f"UPLOAD|mismatch_demo.txt|{len(data)}|{wrong_hash}"))
sock.sendall(data)
print(protocol.recv_line(sock))

print(request("LIST_FILES"))
print(request("LOGOUT"))
sock.close()
