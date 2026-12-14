import socket
import config

DELIMITER = "|"
MESSAGE_END = "\n"
ENCODING = config.ENCODING

# Keep per-socket unread bytes so TCP stream chunking never loses trailing data
_socket_buffers: dict[int, bytearray] = {}

COMMAND_ARGUMENTS = {
    "LOGIN": 1,
    "USERS": 0,
    "LOGOUT": 0,
    "LIST_FILES": 0,
    "UPLOAD": 3,
    "DOWNLOAD": 1,
    "FILE_META": 3,
    "RUN": 1,
    "FILE_OK": 1,
    "FILE_ERROR": 1,
}


def recv_line(sock: socket.socket, buffer_size: int = config.BUFFER_SIZE) -> str:
    """Read a single newline-delimited protocol line from a TCP socket."""
    fd = sock.fileno()
    buf = _socket_buffers.setdefault(fd, bytearray())

    while True:
        newline_idx = buf.find(b"\n")
        if newline_idx != -1:
            line_bytes = bytes(buf[:newline_idx])
            del buf[: newline_idx + 1]
            return line_bytes.decode(ENCODING, errors="replace").strip()

        chunk = sock.recv(buffer_size)
        if not chunk:
            if buf:
                line_bytes = bytes(buf)
                buf.clear()
                return line_bytes.decode(ENCODING, errors="replace").strip()
            raise ConnectionError("Socket closed before complete line was received")

        buf.extend(chunk)


def clear_socket_buffer(sock: socket.socket) -> None:
    """Remove buffered bytes when a socket is closed."""
    _socket_buffers.pop(sock.fileno(), None)


def parse_message(raw_message: str) -> tuple[str, list[str]]:
    raw_message = raw_message.strip()
    if not raw_message:
        return "", []

    parts = raw_message.split(DELIMITER)
    command = parts[0].strip().upper()
    args = [part.strip() for part in parts[1:]]

    return command, args


def validate_command(command: str, args: list[str]) -> tuple[bool, str]:
    if command not in COMMAND_ARGUMENTS:
        return False, f"ERROR | Unknown command '{command}'"

    expected = COMMAND_ARGUMENTS[command]

    if command in ("FILE_OK", "FILE_ERROR"):
        if len(args) not in (1, 2) or not args[0]:
            return False, f"ERROR | {command} expects <filename> [detail]"
        return True, ""

    if len(args) != expected:
        return False, f"ERROR | {command} expects {expected} argument(s)"

    if command == "LOGIN" and not args[0]:
        return False, "ERROR | Username cannot be empty"

    if command in ("UPLOAD", "FILE_META"):
        filename, size_str, sha256_hash = args
        if not filename:
            return False, f"ERROR | {command} filename cannot be empty"
        try:
            file_size = int(size_str)
            if file_size < 0:
                return False, f"ERROR | {command} size must be non-negative"
        except ValueError:
            return False, f"ERROR | {command} size must be a valid integer"
        if not sha256_hash:
            return False, f"ERROR | {command} sha256 hash cannot be empty"

    if command == "DOWNLOAD" and not args[0]:
        return False, "ERROR | DOWNLOAD filename cannot be empty"

    if command == "RUN" and not args[0]:
        return False, "ERROR | RUN command cannot be empty"

    return True, ""


def frame_message(message: str) -> bytes:
    return (message + MESSAGE_END).encode(ENCODING)


def create_response(status: str, message: str) -> str:
    return f"{status} | {message}"


def build_run_request(server_cmd: str) -> str:
    return f"RUN{DELIMITER} {server_cmd.strip().upper()}"
