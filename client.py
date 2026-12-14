import socket
import sys
from pathlib import Path

import config
import file_integrity
import file_transfer
import protocol

HELP_TEXT = """
Commands:
  USERS                  show online users
  LIST_FILES             show files on the server
  UPLOAD <local_path>    upload a file to the server
  DOWNLOAD <filename>    download a file from the server
  RUN <command>          TIME, HOSTNAME, SERVER_INFO, LIST_FILES
  HELP                   show this help
  LOGOUT (or EXIT)       disconnect
"""

INTERNAL_COMMANDS = ("FILE_META", "FILE_OK", "FILE_ERROR")


def send_line(sock: socket.socket, message: str) -> None:
    sock.sendall(protocol.frame_message(message))


def show_reply(reply: str) -> None:
    print(f"Server: {reply}")


def connect(host: str, port: int) -> socket.socket | None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(10)
    try:
        sock.connect((host, port))
    except socket.timeout:
        print(f"Connection to {host}:{port} timed out. Check the IP and that the server is running.")
    except ConnectionRefusedError:
        print(f"Connection refused by {host}:{port}. Is server.py running?")
    except OSError as exc:
        print(f"Could not connect to {host}:{port}: {exc}")
    else:
        sock.settimeout(None)
        return sock
    sock.close()
    return None


def login(sock: socket.socket) -> str | None:
    while True:
        name = input("Username (or EXIT): ").strip()
        if name.upper() in ("EXIT", "QUIT"):
            return None
        if not name:
            print("Username cannot be empty.")
            continue
        send_line(sock, f"LOGIN|{name}")
        reply = protocol.recv_line(sock)
        show_reply(reply)
        if reply.upper().startswith("OK"):
            return name
        print("Please choose another username.")


def do_upload(sock: socket.socket, path_text: str) -> None:
    path = Path(path_text.strip().strip("\"'")).expanduser()
    if not path.is_file():
        print(f"Local file not found: {path}")
        return

    local_hash = file_integrity.calculate_sha256(path)
    print(f"SHA-256 before upload : {local_hash}")

    ok, reply = file_transfer.upload_file_from_client(
        sock, path, compute_hash_fn=lambda _p: local_hash
    )
    show_reply(reply)

    cmd, args = protocol.parse_message(reply)
    if cmd == "FILE_OK" and len(args) >= 2:
        server_hash = args[1]
        print(f"SHA-256 on server     : {server_hash}")
        if server_hash.lower() == local_hash.lower():
            print("Hashes match -> upload successful.")
        else:
            print("Hashes differ -> upload NOT trusted.")
    elif cmd == "FILE_ERROR":
        print("Integrity error: hashes do not match. Upload failed.")
    elif not ok:
        print("Upload failed.")


def do_download(sock: socket.socket, name_text: str) -> None:
    filename = file_transfer.sanitize_filename(name_text.strip().strip("\"'"))
    if not filename:
        print("Invalid filename. Use: DOWNLOAD <filename>")
        return

    send_line(sock, f"DOWNLOAD|{filename}")
    header = protocol.recv_line(sock)
    cmd, args = protocol.parse_message(header)
    if cmd != "FILE_META" or len(args) != 3:
        show_reply(header)
        return

    meta_name, size_text, expected_hash = args
    safe_name = file_transfer.sanitize_filename(meta_name)
    if not safe_name or not size_text.isdigit():
        print(f"Bad file metadata from server: {header}")
        return
    file_size = int(size_text)

    config.DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    dest_path = config.DOWNLOADS_DIR / safe_name
    temp_path = config.DOWNLOADS_DIR / f".{safe_name}.download.tmp"

    print(f"Receiving '{safe_name}' ({file_size} bytes)...")
    print(f"Expected SHA-256   : {expected_hash}")
    try:
        file_transfer.receive_file_in_chunks(
            sock, temp_path, file_size, chunk_size=config.BUFFER_SIZE, show_progress=True
        )
    except (ConnectionError, OSError) as exc:
        temp_path.unlink(missing_ok=True)
        print(f"Download interrupted: {exc}")
        raise ConnectionError(str(exc))

    is_valid, actual_hash = file_integrity.verify_sha256(temp_path, expected_hash)
    print(f"Calculated SHA-256 : {actual_hash}")

    if is_valid:
        temp_path.replace(dest_path)
        print(f"Hashes match -> saved to {dest_path}")
        send_line(sock, f"FILE_OK|{safe_name}")
    else:
        temp_path.unlink(missing_ok=True)
        print("Integrity error: hashes do not match. File discarded.")
        send_line(sock, f"FILE_ERROR|{safe_name}")
    show_reply(protocol.recv_line(sock))


def handle_command(sock: socket.socket, line: str) -> bool:
    for name in ("UPLOAD", "DOWNLOAD"):
        if line.upper().startswith(name + "|"):
            line = f"{name} {line[len(name) + 1:].split('|')[0].strip()}"
    parts = line.split(None, 1)
    command = parts[0].upper()
    argument = parts[1].strip() if len(parts) > 1 else ""

    if command == "HELP":
        print(HELP_TEXT)
    elif command in ("LOGOUT", "EXIT", "QUIT"):
        send_line(sock, "LOGOUT")
        show_reply(protocol.recv_line(sock))
        return False
    elif command == "UPLOAD":
        if argument:
            do_upload(sock, argument)
        else:
            print("Usage: UPLOAD <local_path>")
    elif command == "DOWNLOAD":
        if argument:
            do_download(sock, argument)
        else:
            print("Usage: DOWNLOAD <filename>")
    elif command == "RUN":
        send_line(sock, protocol.build_run_request(argument))
        show_reply(protocol.recv_line(sock))
    elif command in INTERNAL_COMMANDS:
        print(f"{command} is used automatically during transfers.")
    else:
        send_line(sock, line)
        show_reply(protocol.recv_line(sock))
    return True


def main() -> None:
    args = sys.argv[1:]
    if args:
        host = args[0]
    else:
        host = input(f"Server IP [{config.CLIENT_CONNECT_HOST}]: ").strip() or config.CLIENT_CONNECT_HOST
    try:
        port = int(args[1]) if len(args) > 1 else config.PORT
    except ValueError:
        print("Port must be a number.")
        return

    sock = connect(host, port)
    if sock is None:
        return
    print(f"Connected to {host}:{port}")

    try:
        name = login(sock)
        if name is None:
            return
        print(HELP_TEXT)
        while True:
            line = input(f"{name}> ").strip()
            if not line:
                continue
            try:
                if not handle_command(sock, line):
                    break
            except (ConnectionError, OSError):
                print("Connection to the server was lost.")
                break
    except (KeyboardInterrupt, EOFError):
        print("\nLeaving...")
    except (ConnectionError, OSError):
        print("Connection to the server was lost.")
    finally:
        protocol.clear_socket_buffer(sock)
        sock.close()
        print("Disconnected.")


if __name__ == "__main__":
    main()
