"""Content addressing: chunking, CID computation and file assembly."""

import hashlib
import json
from collections.abc import Sequence

from pydantic import BaseModel

DEFAULT_CHUNK_SIZE = 256 * 1024


class Manifest(BaseModel):
    """Ordered chunk CIDs plus the metadata needed to rebuild a file."""

    filename: str
    size: int
    chunk_size: int
    chunks: list[str]


def compute_cid(data: bytes) -> str:
    """Return the content identifier of a block.

    Args:
        data: Raw bytes to hash.

    Returns:
        Hex-encoded SHA-256 digest used as the block address.
    """
    return hashlib.sha256(data).hexdigest()


def split_into_chunks(data: bytes, chunk_size: int = DEFAULT_CHUNK_SIZE) -> list[bytes]:
    """Cut a file into consecutive fixed-size pieces.

    Args:
        data: Full file content.
        chunk_size: Maximum size of one piece in bytes.

    Returns:
        Ordered chunks; the last one may be shorter. Empty input gives [].
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    return [data[offset:offset + chunk_size] for offset in range(0, len(data), chunk_size)]


def manifest_to_bytes(manifest: Manifest) -> bytes:
    """Serialize a manifest deterministically so its CID is stable.

    Args:
        manifest: Manifest to serialize.

    Returns:
        Canonical JSON bytes.
    """
    # sort_keys makes the hash independent of field order in the model.
    return json.dumps(manifest.model_dump(), sort_keys=True, separators=(",", ":")).encode("utf-8")


def assemble_file(manifest: Manifest, blocks: Sequence[bytes]) -> bytes:
    """Rebuild a file from its manifest and ordered chunk contents.

    Args:
        manifest: Manifest describing the file.
        blocks: Chunk bytes in manifest order.

    Returns:
        The reconstructed file content.

    Raises:
        ValueError: If a chunk is missing, corrupted, or the total size is wrong.
    """
    if len(blocks) != len(manifest.chunks):
        raise ValueError(f"expected {len(manifest.chunks)} blocks, got {len(blocks)}")
    for cid, block in zip(manifest.chunks, blocks):
        if compute_cid(block) != cid:
            raise ValueError(f"block content does not match cid {cid}")
    data = b"".join(blocks)
    if len(data) != manifest.size:
        raise ValueError("assembled size does not match the manifest")
    return data
