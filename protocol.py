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


def build_upload_header(filename: str, file_size: int, sha256_hash: str) -> str:
    return f"UPLOAD{DELIMITER} {filename}{DELIMITER} {file_size}{DELIMITER} {sha256_hash}"


def build_download_request(filename: str) -> str:
    return f"DOWNLOAD{DELIMITER} {filename}"


def build_run_request(server_cmd: str) -> str:
    return f"RUN{DELIMITER} {server_cmd.strip().upper()}"


def build_file_status(status: str, filename: str, detail: str = "") -> str:
    normalized_status = status.strip().upper()
    if normalized_status not in ("FILE_OK", "FILE_ERROR"):
        raise ValueError(f"Invalid file status: {status}")
    if detail:
        return f"{normalized_status}{DELIMITER} {filename}{DELIMITER} {detail}"
    return f"{normalized_status}{DELIMITER} {filename}"


def handle_request(
    raw_message: str,
    username: str | None,
    conn,
    register_user,
    get_online_users,
    list_files_handler=None,
    run_command_handler=None,
):
    command, args = parse_message(raw_message)

    if not command:
        return create_response("ERROR", "Empty request"), username, True

    valid, error = validate_command(command, args)
    if not valid:
        return error, username, True

    if command == "LOGIN":
        if username is not None:
            return (
                create_response("ERROR", f"Already logged in as {username}"),
                username,
                True,
            )

        candidate_name = args[0].strip()
        success, response = register_user(candidate_name, conn)
        if success:
            return response, candidate_name, True

        return response, None, True

    if username is None:
        return (
            create_response("ERROR", "Please login first"),
            None,
            True,
        )

    if command == "USERS":
        users = get_online_users()
        users_list = ", ".join(users) if users else "No users online"
        return (
            create_response("OK", f"Online users: {users_list}"),
            username,
            True,
        )

    if command == "LOGOUT":
        return (
            create_response("OK", f"Goodbye {username}"),
            username,
            False,
        )

    if command == "LIST_FILES":
        if callable(list_files_handler):
            return list_files_handler(), username, True
        return create_response("ERROR", "LIST_FILES handler not configured"), username, True

    if command == "RUN":
        requested_cmd = args[0].strip().upper()
        if callable(run_command_handler):
            return run_command_handler(requested_cmd, username), username, True
        return create_response("ERROR", "RUN handler not configured"), username, True

    return (
        create_response("ERROR", f"Transfer/verification handler not attached for '{command}'"),
        username,
        True,
    )