"""Secrets: API keys, passwords and tokens for any service a site uses, stored so they don't leak.

- A private value is encrypted with AES-256-GCM before it is saved. The key comes from the
  SECRETS_KEYS environment variable, never from the code or the database, so a copy of the
  database alone shows only scrambled text.
- Each ciphertext is bound to its site (schema) and its row: copied into another site or
  another field, it no longer decrypts.
- Write-only: no screen, API, template or history row ever shows a private value again. People
  see a hint (the last 4 characters of a long value) and can only replace it.
- Only server code reads one, with get_secret(code, key). Owner content (pages, components,
  algorithms in the sandbox) can't: pages get public values only, with <x-public-key>.
"""
import base64
import os
import re
from functools import lru_cache

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import connection

VERSION = "v1"
MAX_VALUE = 8000
HINT_MIN_LENGTH = 16  # shorter values get no hint: 4 characters of 10 give too much away


class SecretError(Exception):
    pass


@lru_cache(maxsize=4)
def _parse_keys(raw):
    keys = []
    for item in (raw or "").split(","):
        item = item.strip()
        if not item:
            continue
        kid, sep, b64 = item.partition(":")
        if not sep or not re.fullmatch(r"[A-Za-z0-9_-]{1,16}", kid):
            raise ImproperlyConfigured("SECRETS_KEYS: each entry is id:base64key")
        try:
            key = base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4))
        except ValueError:
            raise ImproperlyConfigured(f"SECRETS_KEYS: key {kid!r} is not base64")
        if len(key) != 32:
            raise ImproperlyConfigured(f"SECRETS_KEYS: key {kid!r} must be 32 bytes")
        keys.append((kid, key))
    return tuple(keys)


def _keys():
    return _parse_keys(getattr(settings, "SECRETS_KEYS", ""))


def configured():
    try:
        return bool(_keys())
    except ImproperlyConfigured:
        return False


def _aad(field_uid):
    return f"{connection.schema_name}|{field_uid}".encode()


def encrypt(plaintext, field_uid):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    keys = _keys()
    if not keys:
        raise SecretError("Secrets aren't set up on this server (SECRETS_KEYS is empty).")
    kid, key = keys[0]
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, plaintext.encode(), _aad(field_uid))
    return f"{VERSION}.{kid}.{base64.urlsafe_b64encode(nonce + ct).decode()}"


def decrypt(token, field_uid):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    try:
        version, kid, b64 = token.split(".", 2)
        blob = base64.urlsafe_b64decode(b64)
    except ValueError:
        raise SecretError("Damaged secret.")
    key = dict(_keys()).get(kid)
    if version != VERSION or key is None:
        raise SecretError(f"The key {kid!r} that encrypted this secret is not in SECRETS_KEYS.")
    try:
        return AESGCM(key).decrypt(blob[:12], blob[12:], _aad(field_uid)).decode()
    except InvalidTag:
        raise SecretError("This secret doesn't decrypt here (wrong key, site or field).")


def hint_for(value):
    return value[-4:] if len(value) >= HINT_MIN_LENGTH else ""


def set_value(field, value, actor=""):
    """Put a new value in (not saved yet). Private values are encrypted right here."""
    value = (value or "").strip()
    if len(value) > MAX_VALUE:
        raise SecretError(f"At most {MAX_VALUE:,} characters.")
    field.updated_by = actor[:254]
    if field.is_public:
        field.public_value, field.ciphertext, field.hint = value, "", ""
    else:
        field.public_value = ""
        field.ciphertext = encrypt(value, field.uid) if value else ""
        field.hint = hint_for(value)


def make_public(field, public):
    """Switching a private value to public would reveal it, so it is emptied instead."""
    if field.is_public == public:
        return
    field.is_public = public
    field.public_value, field.ciphertext, field.hint = "", "", ""


# ---------------------------------------------------------------- for server code only
def get_secret(code, key, default=None):
    """The value of one key, decrypted. Only for server code (calling that service):
    never put it in a template, a response, a log or an exception message."""
    from .models import SecretField

    f = SecretField.objects.select_related("secret").filter(secret__code=code, key=key).first()
    if f is None:
        return default
    if f.is_public:
        return f.public_value or default
    if not f.ciphertext:
        return default
    return decrypt(f.ciphertext, f.uid)


def public_values():
    """{(code, key): value} of every public field: these may go into the website."""
    from .models import SecretField

    return {(c, k): v for c, k, v in SecretField.objects.filter(is_public=True)
            .values_list("secret__code", "key", "public_value")}


# ---------------------------------------------------------------- history (no values, ever)
def snapshot(secret):
    """What History keeps about a secret: names and hints, never a value or a ciphertext."""
    return {
        "name": secret.name, "code": secret.code, "description": secret.description,
        "fields": {f.key: ("public: " + f.public_value) if f.is_public else
                   ("private, " + (f"set (…{f.hint})" if f.hint else "set") if f.ciphertext else "private, empty")
                   for f in secret.fields.all()},
    }


def log(secret_id, label, action, before, after, actor):
    import uuid

    from .history import current_batch
    from .models import ChangeLog

    ChangeLog.objects.create(model="secret", object_id=secret_id, label=label[:200], action=action,
                             before=before, after=after, actor=actor[:120], batch=current_batch() or uuid.uuid4().hex)
