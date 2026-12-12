from pathlib import Path
import socket
import config
import protocol


def sanitize_filename(raw_filename: str) -> str | None:
    clean_name = raw_filename.strip()
    if not clean_name or clean_name in (".", ".."):
        return None
    if "/" in clean_name or "\\" in clean_name:
        return None
    if Path(clean_name).name != clean_name:
        return None
    return clean_name


def list_server_files(server_dir: Path = config.SERVER_FILES_DIR) -> list[tuple[str, int]]:
    server_dir.mkdir(parents=True, exist_ok=True)
    files: list[tuple[str, int]] = []
    for entry in sorted(server_dir.iterdir(), key=lambda p: p.name.lower()):
        if entry.is_file() and not entry.name.endswith(".tmp"):
            files.append((entry.name, entry.stat().st_size))
    return files


def handle_list_files(server_dir: Path = config.SERVER_FILES_DIR) -> str:
    files = list_server_files(server_dir)
    if not files:
        return protocol.create_response("OK", "No files available on server")
    formatted = ", ".join(f"{name} ({size} bytes)" for name, size in files)
    return protocol.create_response("OK", f"Server files: {formatted}")


def send_file_in_chunks(
    sock: socket.socket,
    file_path: Path,
    chunk_size: int = config.BUFFER_SIZE,
) -> int:
    total_sent = 0
    with open(file_path, "rb") as file_obj:
        while True:
            chunk = file_obj.read(chunk_size)
            if not chunk:
                break
            sock.sendall(chunk)
            total_sent += len(chunk)
    return total_sent


def receive_file_in_chunks(
    sock: socket.socket,
    dest_path: Path,
    file_size: int,
    chunk_size: int = config.BUFFER_SIZE,
    show_progress: bool = False,
) -> int:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    received = 0

    # Consume any buffered bytes from protocol.recv_line() first
    buffered = protocol._socket_buffers.get(sock.fileno())

    with open(dest_path, "wb") as file_obj:
        while received < file_size:
            remaining = file_size - received

            if buffered:
                take = min(len(buffered), remaining)
                chunk = bytes(buffered[:take])
                del buffered[:take]
            else:
                chunk = sock.recv(min(chunk_size, remaining))

            if not chunk:
                raise ConnectionError(
                    f"Connection lost during transfer ({received}/{file_size} bytes received)"
                )
            file_obj.write(chunk)
            received += len(chunk)

            if show_progress and file_size > 0:
                percent = (received * 100) / file_size
                print(f"Progress: {percent:.1f}% ({received}/{file_size} bytes)", end="\r")

    if show_progress:
        if file_size == 0:
            print("Progress: 100.0% (0/0 bytes)")
        else:
            print()

    return received


def handle_upload(
    sock: socket.socket,
    username: str,
    raw_filename: str,
    size_str: str,
    expected_hash: str = "",
    server_dir: Path = config.SERVER_FILES_DIR,
    verify_hash_fn=None,
) -> str:
    filename = sanitize_filename(raw_filename)
    if not filename:
        return protocol.create_response("ERROR", f"Invalid filename '{raw_filename}'")

    try:
        file_size = int(size_str)
        if file_size < 0:
            return protocol.create_response("ERROR", "File size cannot be negative")
    except ValueError:
        return protocol.create_response("ERROR", f"Invalid file size '{size_str}'")

    dest_path = server_dir / filename
    temp_path = server_dir / f".{filename}.upload.tmp"

    sock.sendall(
        protocol.frame_message(
            protocol.create_response("OK", f"Ready to receive '{filename}'")
        )
    )

    try:
        receive_file_in_chunks(sock, temp_path, file_size, chunk_size=config.BUFFER_SIZE)
    except (ConnectionError, OSError) as exc:
        temp_path.unlink(missing_ok=True)
        return protocol.create_response("ERROR", f"Upload failed for '{filename}': {exc}")

    # Student 4 Hook: verify SHA-256 after receiving all chunks
    if verify_hash_fn is not None:
        is_valid, actual_hash = verify_hash_fn(temp_path, expected_hash)
        if not is_valid:
            temp_path.unlink(missing_ok=True)
            return f"FILE_ERROR | {filename} | Hash mismatch (got {actual_hash})"
        temp_path.replace(dest_path)
        return f"FILE_OK | {filename} | {actual_hash}"

    temp_path.replace(dest_path)
    return protocol.create_response(
        "OK", f"Uploaded '{filename}' ({file_size} bytes) by {username}"
    )


def handle_download(
    sock: socket.socket,
    username: str,
    raw_filename: str,
    server_dir: Path = config.SERVER_FILES_DIR,
    compute_hash_fn=None,
) -> str | None:
    filename = sanitize_filename(raw_filename)
    if not filename:
        return protocol.create_response("ERROR", f"Invalid filename '{raw_filename}'")

    source_path = server_dir / filename
    if not source_path.is_file():
        return protocol.create_response("ERROR", f"File '{filename}' not found on server")

    file_size = source_path.stat().st_size

    # Student 4 Hook: calculate SHA-256 before transfer
    expected_hash = compute_hash_fn(source_path) if compute_hash_fn else "NOT_COMPUTED"

    meta_header = f"FILE_META|{filename}|{file_size}|{expected_hash}"
    sock.sendall(protocol.frame_message(meta_header))

    try:
        send_file_in_chunks(sock, source_path, chunk_size=config.BUFFER_SIZE)
    except OSError as exc:
        return protocol.create_response("ERROR", f"Error sending '{filename}': {exc}")

    try:
        status_line = protocol.recv_line(sock)
    except ConnectionError:
        return None

    status_cmd, status_args = protocol.parse_message(status_line)
    if status_cmd == "FILE_OK":
        return protocol.create_response(
            "OK", f"Download of '{filename}' completed for {username}"
        )
    if status_cmd == "FILE_ERROR":
        failed_name = status_args[0] if status_args else filename
        return protocol.create_response(
            "ERROR", f"Client reported integrity error for '{failed_name}'"
        )

    return protocol.create_response("ERROR", f"Unexpected download status: '{status_line}'")


def dispatch_file_command(
    command: str,
    args: list[str],
    conn: socket.socket,
    username: str,
    server_dir: Path = config.SERVER_FILES_DIR,
    compute_hash_fn=None,
    verify_hash_fn=None,
) -> str | None:
    """Clean helper called by server.py for file commands."""
    if command == "LIST_FILES":
        return handle_list_files(server_dir)
    if command == "UPLOAD" and len(args) == 3:
        return handle_upload(
            conn,
            username,
            args[0],
            args[1],
            args[2],
            server_dir=server_dir,
            verify_hash_fn=verify_hash_fn,
        )
    if command == "DOWNLOAD" and len(args) == 1:
        return handle_download(
            conn,
            username,
            args[0],
            server_dir=server_dir,
            compute_hash_fn=compute_hash_fn,
        )
    return None


# Client-side transfer helpers (ready for client.py / testing)

def upload_file_from_client(
    sock: socket.socket,
    file_path: Path,
    compute_hash_fn=None,
) -> tuple[bool, str]:
    if not file_path.is_file():
        return False, f"ERROR | Local file not found: '{file_path}'"

    filename = file_path.name
    file_size = file_path.stat().st_size

    # Student 4 Hook: compute SHA-256 before sending
    file_hash = compute_hash_fn(file_path) if compute_hash_fn else "NOT_COMPUTED"

    sock.sendall(protocol.frame_message(f"UPLOAD|{filename}|{file_size}|{file_hash}"))
    ready_reply = protocol.recv_line(sock)
    if not ready_reply.upper().startswith("OK"):
        return False, ready_reply

    send_file_in_chunks(sock, file_path, chunk_size=config.BUFFER_SIZE)
    final_reply = protocol.recv_line(sock)
    is_ok = final_reply.upper().startswith(("OK", "FILE_OK"))
    return is_ok, final_reply


def download_file_to_client(
    sock: socket.socket,
    raw_filename: str,
    downloads_dir: Path = config.DOWNLOADS_DIR,
    verify_hash_fn=None,
    show_progress: bool = True,
) -> tuple[bool, str]:
    filename = sanitize_filename(raw_filename)
    if not filename:
        return False, f"ERROR | Invalid filename '{raw_filename}'"

    sock.sendall(protocol.frame_message(f"DOWNLOAD|{filename}"))
    header_line = protocol.recv_line(sock)

    cmd, args = protocol.parse_message(header_line)
    if cmd != "FILE_META":
        return False, header_line

    if len(args) != 3:
        return False, f"ERROR | Malformed FILE_META header: '{header_line}'"

    meta_filename, size_str, expected_hash = args
    safe_name = sanitize_filename(meta_filename)
    if not safe_name:
        return False, f"ERROR | Unsafe filename in metadata: '{meta_filename}'"

    try:
        file_size = int(size_str)
        if file_size < 0:
            return False, f"ERROR | Invalid file size in metadata: '{size_str}'"
    except ValueError:
        return False, f"ERROR | Invalid file size in metadata: '{size_str}'"

    downloads_dir.mkdir(parents=True, exist_ok=True)
    dest_path = downloads_dir / safe_name
    temp_path = downloads_dir / f".{safe_name}.download.tmp"

    try:
        receive_file_in_chunks(
            sock,
            temp_path,
            file_size,
            chunk_size=config.BUFFER_SIZE,
            show_progress=show_progress,
        )
    except (ConnectionError, OSError) as exc:
        temp_path.unlink(missing_ok=True)
        return False, f"ERROR | Download interrupted: {exc}"

    # Student 4 Hook: verify SHA-256 after saving received chunks
    if verify_hash_fn is not None:
        is_valid, _ = verify_hash_fn(temp_path, expected_hash)
        if not is_valid:
            temp_path.unlink(missing_ok=True)
            sock.sendall(protocol.frame_message(f"FILE_ERROR|{safe_name}"))
            ack = protocol.recv_line(sock)
            return False, ack

    temp_path.replace(dest_path)
    sock.sendall(protocol.frame_message(f"FILE_OK|{safe_name}"))
    ack = protocol.recv_line(sock)
    return ack.upper().startswith("OK"), ack