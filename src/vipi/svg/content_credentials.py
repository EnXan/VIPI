"""Extract detector text from an embedded C2PA manifest store."""

import base64
from io import BytesIO
import json


NAMESPACE = "http://c2pa.org/manifest"
_MIME_TYPE = "application/x-c2pa-manifest-store"
_HASH_ASSERTION = ("assertion_store", "c2pa.hash.data")
_HASH_FIELDS = {
    (*_HASH_ASSERTION, "hash"),
    *(
        ("claim", name, "[]", "hash")
        for name in ("assertions", "created_assertions", "gathered_assertions")
    ),
    *(
        (
            "assertion_store",
            label,
            "actions",
            "[]",
            "parameters",
            "ingredients",
            "[]",
            "hash",
        )
        for label in ("c2pa.actions", "c2pa.actions.v2")
    ),
}
_PADDING_FIELDS = {(*_HASH_ASSERTION, "pad"), (*_HASH_ASSERTION, "pad2")}


def manifest_text(encoded):
    """Return structured text, or None to keep checking the original reading."""
    try:
        data = base64.b64decode("".join(encoded.split()), validate=True)
    except ValueError:
        return None
    if not _is_complete_box(data):
        return None
    try:
        from c2pa import C2paError, Context, Reader
    except (ImportError, OSError):
        return None

    try:
        # Read the embedded store only. Signature trust does not make its text safe.
        context = Context.from_dict(
            {
                "verify": {
                    "verify_after_reading": False,
                    "remote_manifest_fetch": False,
                    "ocsp_fetch": False,
                },
                "core": {"allowed_network_hosts": []},
            }
        )
        with Reader(_MIME_TYPE, BytesIO(data), context=context) as reader:
            report = json.loads(reader.detailed_json())
        manifests = report.get("manifests", {})
        if (
            not isinstance(manifests, dict)
            or report.get("active_manifest") not in manifests
        ):
            return None
        validation = report.get("validation_results") or {}
        if (validation.get("activeManifest") or {}).get("failure"):
            return None
        return "\n".join(_text_fields(manifests)).strip() or None
    except (C2paError, OSError, ValueError, RecursionError):
        return None


def _is_complete_box(data):
    """Require one JUMBF superbox covering the entire decoded value."""
    if len(data) < 8 or data[4:8] != b"jumb":
        return False
    size = int.from_bytes(data[:4], "big")
    if size == 1:
        return len(data) >= 16 and int.from_bytes(data[8:16], "big") == len(data)
    return size == len(data)


def _text_fields(value, path=()):
    if isinstance(value, str):
        if not _known_binary(value, path):
            yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _text_fields(item, (*path, key))
    elif isinstance(value, list):
        for item in value:
            yield from _text_fields(item, (*path, "[]"))


def _known_binary(value, path):
    # The SDK serializes CBOR byte strings in diagnostic notation. Interpret
    # it as binary only in standard fields with the expected byte content.
    field = path[1:]  # The first key is the manifest identifier.
    if field not in _HASH_FIELDS and field not in _PADDING_FIELDS:
        return False
    if not (value.startswith("b64'") and value.endswith("'")):
        return False
    try:
        data = base64.b64decode(value[4:-1], validate=True)
    except ValueError:
        return False
    if field in _HASH_FIELDS:
        return len(data) in {32, 48, 64}  # SHA-256, SHA-384 and SHA-512.
    return not any(data)
