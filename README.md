# TCP Client/Server Application

Communication Technology final project: a Python TCP server that handles multiple clients, shares files with SHA-256 integrity verification, and runs a small allow-list of safe server commands.

## Requirements

- Python 3.10 or newer (standard library only)
- All devices on the same local network. If clients cannot connect, allow Python through the server's firewall for TCP port 5050.

## Project files

| File | Purpose |
|---|---|
| `config.py` | Shared settings: host, port, buffer sizes, encoding, folders, log file, allowed commands |
| `server.py` | Accepts clients, one thread per client, dispatches requests |
| `client.py` | Command-line client |
| `protocol.py` | Message parsing, validation and framing |
| `file_transfer.py` | `LIST_FILES`, upload and download in chunks |
| `file_integrity.py` | SHA-256 calculation and verification |
| `ST5_commands.py` | Allow-listed `RUN` commands |
| `logger.py` | Writes events to `server.log` |
| `demo_hash_mismatch.py` | Optional demo: uploads with a wrong SHA-256 to show the integrity error |
| `server_files/` | Files available for download; uploads are saved here |
| `downloads/` | Files downloaded by a client are saved here |

## How to run

1. On the server device:

   ```
   python server.py
   ```

   It prints the server IP and port (5050).

2. On each client device or terminal window:

   ```
   python client.py <server_ip>
   ```

   On the same machine use `python client.py 127.0.0.1`.

3. Enter a username. A username that is already in use is rejected.

## Client commands

| Command | Description |
|---|---|
| `USERS` | List online users |
| `LIST_FILES` | List files on the server |
| `UPLOAD <local_path>` | Upload a file to `server_files/` |
| `DOWNLOAD <filename>` | Download a file into `downloads/` |
| `RUN TIME` | Server date and time |
| `RUN HOSTNAME` | Server hostname |
| `RUN SERVER_INFO` | Hostname, OS, Python version, port |
| `RUN LIST_FILES` | Same listing as `LIST_FILES` |
| `HELP` | Show commands |
| `LOGOUT` / `EXIT` | Disconnect |

Any other `RUN` command is rejected.

## Protocol

Text messages, one per line, fields separated by `|`.

- Requests: `LOGIN|name`, `USERS`, `LIST_FILES`, `UPLOAD|filename|size|sha256`, `DOWNLOAD|filename`, `RUN|COMMAND`, `LOGOUT`
- Replies: `OK | message` or `ERROR | message`
- Download: server sends `FILE_META|filename|size|sha256` followed by the file bytes; the client answers `FILE_OK|filename` or `FILE_ERROR|filename`
- Upload: server replies `OK | Ready to receive ...`, the client sends the bytes, the server replies `FILE_OK | filename | sha256` or `FILE_ERROR | filename | Hash mismatch ...`

## SHA-256 verification

The sender hashes the file before sending and includes the hash in the metadata. The receiver saves to a temporary file, hashes it again and compares. A match completes the transfer; a mismatch deletes the file and reports `FILE_ERROR`. Both hashes are printed by the client.

## Logging

`server.log` is created when the server starts and records startup, connections, logins, requests, file transfers, `RUN` commands, errors and disconnections.

## Demo checklist

1. Start the server and show the IP and port.
2. Connect three clients; try a duplicate username.
3. `USERS` and `LIST_FILES`.
4. Upload a file and show the matching SHA-256 values.
5. Download a file from another client and show the matching hashes.
6. `RUN TIME`, `RUN HOSTNAME`, `RUN SERVER_INFO`, then an unsupported command.
7. Test a missing file and an unknown command.
   Optional: with the server running, `python demo_hash_mismatch.py` shows a hash mismatch being rejected.
8. Log out, stop the server and open `server.log`.
