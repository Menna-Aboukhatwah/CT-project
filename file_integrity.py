import hashlib
import hmac

import config


def calculate_sha256(file_path, chunk_size=config.HASH_CHUNK_SIZE):
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")

    digest = hashlib.sha256()

    with open(file_path, "rb") as file:
        while True:
            chunk = file.read(chunk_size)

            if not chunk:
                break

            digest.update(chunk)

    return digest.hexdigest()


def verify_sha256(file_path, expected_hash, chunk_size=config.HASH_CHUNK_SIZE):
    actual_hash = calculate_sha256(file_path, chunk_size)

    if not isinstance(expected_hash, str):
        return False, actual_hash

    expected_hash = expected_hash.strip().lower()

    if len(expected_hash) != 64:
        return False, actual_hash

    if any(character not in "0123456789abcdef" for character in expected_hash):
        return False, actual_hash

    is_valid = hmac.compare_digest(actual_hash, expected_hash)

    return is_valid, actual_hash
