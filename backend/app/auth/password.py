import bcrypt


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if not plain_password or not hashed_password or not isinstance(plain_password, str):
        return False
    try:
        plain_bytes = plain_password.encode("utf-8")
        if isinstance(hashed_password, bytes):
            hash_bytes = hashed_password
        elif isinstance(hashed_password, str):
            hash_bytes = hashed_password.strip().encode("utf-8")
        else:
            return False

        if not hash_bytes:
            return False

        return bcrypt.checkpw(plain_bytes, hash_bytes)
    except (ValueError, TypeError):
        return False


def get_password_hash(password: str) -> str:
    if not password or not isinstance(password, str):
        raise ValueError("Password must be a non-empty string.")
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        raise ValueError("Password cannot exceed 72 bytes.")
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("utf-8")
