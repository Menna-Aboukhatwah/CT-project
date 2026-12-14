from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent

HOST = "0.0.0.0"
CLIENT_CONNECT_HOST = "127.0.0.1"
PORT = 5050
BUFFER_SIZE = 4096
HASH_CHUNK_SIZE = 65536
ENCODING = "utf-8"
MAX_PENDING_CONNECTIONS = 10


SERVER_FILES_DIR = BASE_DIR / "server_files"
DOWNLOADS_DIR = BASE_DIR / "downloads"
LOG_FILE = BASE_DIR / "server.log"

ALLOWED_COMMANDS = ("TIME", "HOSTNAME", "SERVER_INFO", "LIST_FILES")

SERVER_FILES_DIR.mkdir(parents=True, exist_ok=True)
DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)