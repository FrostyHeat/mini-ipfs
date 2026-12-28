"""Business logic shared by the HTTP routes."""

from fastapi import HTTPException

from .chunking import Manifest, assemble_file, compute_cid, manifest_to_bytes, split_into_chunks
from .peers import PeerNetwork
from .storage import BlockStore


async def ingest_file(data: bytes, filename: str, store: BlockStore, chunk_size: int) -> tuple[str, Manifest]:
    """Chunk a file and store every block plus the manifest.

    Args:
        data: Uploaded file content.
        filename: Name kept in the manifest for downloads.
        store: Local storage.
        chunk_size: Chunk size in bytes.

    Returns:
        Manifest CID and the manifest itself.
    """
    # TODO: stream large uploads instead of holding them fully in memory.
    chunks = split_into_chunks(data, chunk_size)
    cids = []
    for chunk in chunks:
        cid = compute_cid(chunk)
        await store.put_block(cid, chunk)
        cids.append(cid)
    manifest = Manifest(filename=filename, size=len(data), chunk_size=chunk_size, chunks=cids)
    manifest_cid = compute_cid(manifest_to_bytes(manifest))
    await store.put_manifest(manifest_cid, manifest)
    return manifest_cid, manifest


async def resolve_manifest(cid: str, store: BlockStore, network: PeerNetwork, *, allow_fetch: bool = True) -> Manifest:
    """Get a manifest locally or pull it from a peer.

    Args:
        cid: Manifest content identifier.
        store: Local storage.
        network: Peer registry used on a local miss.
        allow_fetch: False serves only the local copy (peer-to-peer lookups).

    Returns:
        The manifest; a pulled copy is cached locally.

    Raises:
        HTTPException: 404 if nobody has it, 502 on a CID mismatch.
    """
    manifest = await store.get_manifest(cid)
    if manifest is None and allow_fetch:
        manifest = await network.fetch_manifest(cid)
        if manifest is not None:
            if compute_cid(manifest_to_bytes(manifest)) != cid:
                raise HTTPException(status_code=502, detail="peer returned a manifest with a wrong cid")
            await store.put_manifest(cid, manifest)
    if manifest is None:
        raise HTTPException(status_code=404, detail=f"manifest {cid} not found")
    return manifest


async def resolve_block(cid: str, store: BlockStore, network: PeerNetwork) -> bytes:
    """Get a block locally, or pull it from a peer and cache it.

    Args:
        cid: Block content identifier.
        store: Local storage.
        network: Peer registry used on a local miss.

    Returns:
        Verified block bytes.

    Raises:
        HTTPException: 404 if nobody has it, 502 on a CID mismatch.
    """
    data = await store.get_block(cid)
    if data is not None:
        return data
    data = await network.fetch_block(cid)
    if data is None:
        raise HTTPException(status_code=404, detail=f"block {cid} not found")
    if compute_cid(data) != cid:
        raise HTTPException(status_code=502, detail=f"peer returned a corrupt block {cid}")
    await store.put_block(cid, data)
    return data


async def collect_file(manifest: Manifest, store: BlockStore, network: PeerNetwork) -> bytes:
    """Fetch all chunks of a manifest and glue the file back together.

    Args:
        manifest: Manifest of the requested file.
        store: Local storage.
        network: Peer registry for missing chunks.

    Returns:
        The reconstructed file content.
    """
    cache: dict[str, bytes] = {}
    for cid in dict.fromkeys(manifest.chunks):  # identical chunks are fetched once
        cache[cid] = await resolve_block(cid, store, network)
    blocks = [cache[cid] for cid in manifest.chunks]
    try:
        return assemble_file(manifest, blocks)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
