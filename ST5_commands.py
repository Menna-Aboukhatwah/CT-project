
import platform
import socket
from datetime import datetime

import config
import protocol
import file_transfer


def get_server_time() -> str:
    """Return the server's current date and time as text."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_server_hostname() -> str:
    """Return the server's hostname."""
    return socket.gethostname()


def get_server_info() -> str:
    """Return basic information about the server as one line of text."""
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
    """
    Check a RUN request and return the full response text for the client.

    requested_command is the text after "RUN|" (for example "TIME").
    username is not used yet, but it is accepted so this function matches
    the run_command_handler(requested_cmd, username) call in protocol.py.
    """
    # The server does not change the case of the arguments, so do it here
    command = requested_command.strip().upper()

    # 1. Allow-list check: reject anything that is not approved
    if command not in config.ALLOWED_COMMANDS:
        allowed_text = ", ".join(config.ALLOWED_COMMANDS)
        return protocol.create_response(
            "ERROR",
            f"Unsupported command '{command}'. Allowed commands: {allowed_text}",
        )

    # 2. Run the approved command (plain Python only, no shell)
    try:
        if command == "TIME":
            return protocol.create_response("OK", f"Server time: {get_server_time()}")

        if command == "HOSTNAME":
            return protocol.create_response("OK", f"Server hostname: {get_server_hostname()}")

        if command == "SERVER_INFO":
            return protocol.create_response("OK", get_server_info())

        if command == "LIST_FILES":
            # Reuse Student 3's function instead of writing a second one
            return file_transfer.handle_list_files(config.SERVER_FILES_DIR)

    except Exception as error:
        return protocol.create_response("ERROR", f"Could not run '{command}': {error}")

    # Only reached if a command is added to ALLOWED_COMMANDS but not coded above
    return protocol.create_response("ERROR", f"Command '{command}' is not implemented yet")