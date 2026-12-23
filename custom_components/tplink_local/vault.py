"""Optional encrypted account for explicit admin confirmations only."""

import json
import os
import stat

from cryptography.fernet import Fernet


def _cipher(path, create):
    flags = os.O_NOFOLLOW | os.O_NONBLOCK
    if create:
        try:
            fd = os.open(path, flags | os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "wb") as out:
                out.write(Fernet.generate_key())
                out.flush()
                os.fsync(fd)
    fd = os.open(path, flags | os.O_RDONLY)
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_mode & 0o077
            or info.st_uid != os.geteuid()
            or info.st_nlink != 1
            or info.st_size != 44
        ):
            raise ValueError("Unsafe key file")
        return Fernet(os.read(fd, 44))
    finally:
        os.close(fd)


def seal(path, username, password):
    data = json.dumps([username, password]).encode()
    return _cipher(path, True).encrypt(data).decode()


def open_account(path, token):
    username, password = json.loads(_cipher(path, False).decrypt(token.encode()))
    return {"username": username, "password": password}
