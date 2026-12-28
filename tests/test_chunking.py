"""Unit tests for chunking, CID computation and file assembly."""

import os

import pytest

from ipfs_node.chunking import Manifest, assemble_file, compute_cid, manifest_to_bytes, split_into_chunks


def make_manifest(data: bytes, chunk_size: int = 4) -> tuple[Manifest, list[bytes]]:
    """Build a manifest and its blocks for a given payload.

    Args:
        data: File content to describe.
        chunk_size: Chunk size used for splitting.

    Returns:
        Manifest and the ordered block list.
    """
    blocks = split_into_chunks(data, chunk_size)
    manifest = Manifest(
        filename="test.bin",
        size=len(data),
        chunk_size=chunk_size,
        chunks=[compute_cid(b) for b in blocks],
    )
    return manifest, blocks


def test_split_keeps_order_and_tail() -> None:
    """Chunks cover the payload in order, the last one holds the remainder."""
    assert split_into_chunks(b"abcdefghij", 4) == [b"abcd", b"efgh", b"ij"]


def test_split_exact_multiple() -> None:
    """No empty trailing chunk when the size divides evenly."""
    assert split_into_chunks(b"abcdefgh", 4) == [b"abcd", b"efgh"]


def test_split_empty_input() -> None:
    """An empty file produces no chunks."""
    assert split_into_chunks(b"", 4) == []


def test_split_rejects_non_positive_size() -> None:
    """Zero or negative chunk size is a configuration error."""
    with pytest.raises(ValueError):
        split_into_chunks(b"data", 0)


def test_split_roundtrip() -> None:
    """Joining chunks reproduces the original bytes."""
    data = os.urandom(10_000)
    assert b"".join(split_into_chunks(data, 256)) == data


def test_cid_known_vector() -> None:
    """CID is the hex SHA-256 of the content, checked against a known digest."""
    assert compute_cid(b"abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_cid_is_content_sensitive() -> None:
    """Flipping one byte changes the CID."""
    assert compute_cid(b"hello world") != compute_cid(b"hello worle")


def test_manifest_cid_is_deterministic() -> None:
    """Equal manifests serialize identically regardless of dict key order."""
    fields = {"filename": "a.bin", "size": 3, "chunk_size": 4, "chunks": [compute_cid(b"abc")]}
    first = Manifest.model_validate(fields)
    second = Manifest.model_validate(dict(reversed(list(fields.items()))))
    assert manifest_to_bytes(first) == manifest_to_bytes(second)


def test_assemble_roundtrip() -> None:
    """A file rebuilt from its manifest equals the original."""
    data = os.urandom(1_000)
    manifest, blocks = make_manifest(data, 64)
    assert assemble_file(manifest, blocks) == data


def test_assemble_empty_file() -> None:
    """An empty manifest assembles into empty bytes."""
    manifest, blocks = make_manifest(b"")
    assert assemble_file(manifest, blocks) == b""


def test_assemble_rejects_corrupted_block() -> None:
    """A block that does not match its CID fails the integrity check."""
    manifest, blocks = make_manifest(b"abcdefgh", 4)
    blocks[1] = b"XXXX"
    with pytest.raises(ValueError, match="does not match cid"):
        assemble_file(manifest, blocks)


def test_assemble_rejects_missing_block() -> None:
    """Losing a chunk is detected before assembly."""
    manifest, blocks = make_manifest(b"abcdefgh", 4)
    with pytest.raises(ValueError, match="expected 2 blocks"):
        assemble_file(manifest, blocks[:1])


def test_assemble_rejects_size_mismatch() -> None:
    """Total size is validated against the manifest."""
    manifest, blocks = make_manifest(b"abcdefgh", 4)
    manifest.size = 999
    with pytest.raises(ValueError, match="size"):
        assemble_file(manifest, blocks)
