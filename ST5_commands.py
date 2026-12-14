
import platform
import socket
from datetime import datetime

import config
import protocol
import file_transfer


def get_server_time() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_server_hostname() -> str:
    return socket.gethostname()


def get_server_info() -> str:
    hostname = socket.gethostname()
    os_name = platform.system()
    os_version = platform.release()
    python_version = platform.python_version()
    return (
        f"Hostname: {hostname}, "
        f"OS: {os_name} {os_version}, "
        f"Python: {python_version}, "
        f"Port: {config.PORT}"
    )


def run_command(requested_command: str, username: str | None = None) -> str:
    command = requested_command.strip().upper()

    if command not in config.ALLOWED_COMMANDS:
        allowed_text = ", ".join(config.ALLOWED_COMMANDS)
        return protocol.create_response(
            "ERROR",
            f"Unsupported command '{command}'. Allowed commands: {allowed_text}",
        )

    try:
        if command == "TIME":
            return protocol.create_response("OK", f"Server time: {get_server_time()}")

        if command == "HOSTNAME":
            return protocol.create_response("OK", f"Server hostname: {get_server_hostname()}")

        if command == "SERVER_INFO":
            return protocol.create_response("OK", get_server_info())

        if command == "LIST_FILES":
            return file_transfer.handle_list_files(config.SERVER_FILES_DIR)

    except Exception as error:
        return protocol.create_response("ERROR", f"Could not run '{command}': {error}")

    return protocol.create_response("ERROR", f"Command '{command}' is not implemented yet")