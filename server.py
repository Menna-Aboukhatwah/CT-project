import socket
import threading
import config
import protocol
import file_transfer
import file_integrity  # Student 4: SHA-256 file integrity
import ST5_commands  # Student 5: allow-listed RUN commands
import logger

active_clients: dict[str, socket.socket] = {}
clients_lock = threading.Lock()


def get_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as temp_sock:
            temp_sock.connect(("8.8.8.8", 80))
            return temp_sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def log_event(message: str, level: str = "INFO") -> None:
    logger.log_event(message, level)


def register_user(username: str, conn: socket.socket) -> tuple[bool, str]:
    clean_name = username.strip()
    if not clean_name:
        return False, "ERROR | Username cannot be empty"

    with clients_lock:
        if clean_name in active_clients:
            return False, f"ERROR | Username '{clean_name}' is already in use"
        active_clients[clean_name] = conn
    return True, f"OK | Welcome {clean_name}"


def remove_user(username: str | None) -> None:
    if not username:
        return
    with clients_lock:
        active_clients.pop(username, None)


def get_online_users() -> list[str]:
    with clients_lock:
        return list(active_clients.keys())


def _level_for(response: str | None) -> str:
    """Pick the log level from the protocol status at the start of a reply."""
    status = (response or "").split("|")[0].strip().upper()
    if status == "FILE_ERROR":
        return "ERROR"
    if status == "ERROR":
        return "WARNING"
    return "INFO"


def dispatch_request(
    raw_message: str, username: str | None, conn: socket.socket
) -> tuple[str | None, str | None, bool]:
    who = username or "not-logged-in"
    command, args = protocol.parse_message(raw_message)

    if not command:
        log_event(f"[{who}] Empty request received.", "WARNING")
        return protocol.create_response("ERROR", "Empty request"), username, True

    valid, error = protocol.validate_command(command, args)
    if not valid:
        log_event(f"[{who}] Invalid request '{raw_message}' -> {error}", "WARNING")
        return error, username, True

    if command == "LOGIN":
        if username is not None:
            log_event(f"[{who}] Repeated LOGIN rejected.", "WARNING")
            return f"ERROR | Already logged in as {username}", username, True

        candidate_name = args[0].strip()
        success, response = register_user(candidate_name, conn)
        if success:
            log_event(f"User '{candidate_name}' logged in.")
            return response, candidate_name, True
        log_event(f"Login rejected for '{candidate_name}': {response}", "WARNING")
        return response, None, True

    if username is None:
        log_event(f"Command {command} refused: client not logged in.", "WARNING")
        return "ERROR | Please login first using: LOGIN | <username>", None, True

    if command == "RUN":
        log_event(f"User '{username}' requested RUN {args[0]}.")
        result = ST5_commands.run_command(args[0], username)
        log_event(f"RUN {args[0]} for '{username}' -> {result}", _level_for(result))
        return result, username, True

    if command == "LOGOUT":
        log_event(f"User '{username}' requested logout.")
        return f"OK | Goodbye {username}", username, False

    if command == "USERS":
        log_event(f"User '{username}' requested the online users list.")
        users_list = ", ".join(get_online_users())
        return f"OK | Online users: {users_list}", username, True

    if command in ("LIST_FILES", "UPLOAD", "DOWNLOAD"):
        detail = f" {args[0]}" if args else ""
        log_event(f"User '{username}' requested {command}{detail}.")
        result = file_transfer.dispatch_file_command(
            command,
            args,
            conn,
            username,
            server_dir=config.SERVER_FILES_DIR,
            # Student 4: SHA-256 file integrity
            compute_hash_fn=file_integrity.calculate_sha256,
            verify_hash_fn=file_integrity.verify_sha256,
        )
        log_event(f"{command}{detail} for '{username}' -> {result}", _level_for(result))
        return result, username, True

    # FILE_META / FILE_OK / FILE_ERROR sent outside a transfer, or anything else
    log_event(f"[{username}] Unsupported command '{command}'.", "WARNING")
    return f"ERROR | Unknown or unsupported command '{command}'", username, True


def handle_client(conn: socket.socket, addr: tuple[str, int]) -> None:
    client_ip, client_port = addr
    username: str | None = None
    log_event(f"New connection from {client_ip}:{client_port}")

    try:
        while True:
            try:
                message = protocol.recv_line(conn, config.BUFFER_SIZE)
            except ConnectionError:
                break

            if not message:
                continue

            response, username, keep_alive = dispatch_request(message, username, conn)
            if response is not None:
                conn.sendall(protocol.frame_message(response))

            if not keep_alive:
                break

    except ConnectionResetError:
        log_event(
            f"Connection reset unexpectedly by {client_ip}:{client_port} (user={username})",
            "ERROR",
        )
    except Exception as exc:
        log_event(f"Error handling client {client_ip}:{client_port}: {exc!r}", "ERROR")
    finally:
        remove_user(username)
        protocol.clear_socket_buffer(conn)
        conn.close()
        log_event(f"Disconnected {client_ip}:{client_port} (user={username})")


def start_server() -> None:
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    try:
        server_socket.bind((config.HOST, config.PORT))
    except OSError as exc:
        log_event(f"Could not bind to {config.HOST}:{config.PORT}: {exc}", "ERROR")
        server_socket.close()
        return
    server_socket.listen(config.MAX_PENDING_CONNECTIONS)

    local_ip = get_local_ip()
    log_event(f"Server started on {local_ip}:{config.PORT} (bound to {config.HOST})")
    print(f"Server running -> Local IP: {local_ip} | Port: {config.PORT}")

    try:
        while True:
            conn, addr = server_socket.accept()
            client_thread = threading.Thread(
                target=handle_client,
                args=(conn, addr),
                daemon=True,
            )
            client_thread.start()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        log_event("Server shut down manually.")
    finally:
        server_socket.close()


if __name__ == "__main__":
    start_server()
