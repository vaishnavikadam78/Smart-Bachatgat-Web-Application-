import base64
import binascii
import hashlib
import hmac
import os

from django.contrib.auth.hashers import check_password
from passlib.context import CryptContext


_passlib_context = CryptContext(
    schemes=('bcrypt', 'bcrypt_sha256', 'pbkdf2_sha256', 'pbkdf2_sha512'),
    deprecated='auto',
)


def hash_password(password):
    salt = os.urandom(32)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 100000)
    return base64.b64encode(salt + digest).decode('ascii')


def verify_password(password, encoded):
    if not encoded:
        return False

    if encoded.startswith(('pbkdf2_sha256$', 'pbkdf2_sha1$', 'bcrypt_sha256$', 'scrypt$')):
        return check_password(password, encoded)

    try:
        if _passlib_context.identify(encoded):
            return _passlib_context.verify(password, encoded)
    except (RuntimeError, TypeError, ValueError):
        return False

    try:
        decoded = base64.b64decode(encoded.encode('ascii'), validate=True)
    except (binascii.Error, UnicodeEncodeError, ValueError):
        decoded = b''

    if len(decoded) > 32:
        salt, stored_digest = decoded[:32], decoded[32:]
        digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 100000)
        if hmac.compare_digest(digest, stored_digest):
            return True

    return hmac.compare_digest(password, encoded)
