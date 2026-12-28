"""HTTP API of the node."""

from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, HttpUrl

from .chunking import Manifest
from .config import Settings
from .peers import PeerNetwork
from .service import collect_file, ingest_file, resolve_manifest
from .storage import BlockStore

router = APIRouter()


class UploadResult(BaseModel):
    """Response body of a successful upload."""

    cid: str
    size: int
    chunks: int


class PeerAddress(BaseModel):
    """Body of a peer registration request."""

    url: HttpUrl


class PeerList(BaseModel):
    """Currently known peers."""

    peers: list[str]


def get_store(request: Request) -> BlockStore:
    """Take the storage instance from application state.

    Args:
        request: Incoming request.

    Returns:
        This node's block store.
    """
    return request.app.state.store


def get_network(request: Request) -> PeerNetwork:
    """Take the peer registry from application state.

    Args:
        request: Current request.

    Returns:
        This node's peer network.
    """
    return request.app.state.network


def get_settings(request: Request) -> Settings:
    """Take settings from application state.

    Args:
        request: The active request.

    Returns:
        Node settings.
    """
    return request.app.state.settings


StoreDep = Annotated[BlockStore, Depends(get_store)]
NetworkDep = Annotated[PeerNetwork, Depends(get_network)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.put("/files", tags=["files"], summary="Upload a file")
async def upload_file(
    file: UploadFile,
    background: BackgroundTasks,
    store: StoreDep,
    network: NetworkDep,
    settings: SettingsDep,
    replicate: bool = Query(True, description="Push the file to peers; internal replication sets this to false."),
) -> UploadResult:
    """Chunk the upload, store blocks and manifest, return the root CID.

    Args:
        file: Multipart file part.
        background: Task queue executed after the response is sent.
        store: Local storage.
        network: Peer registry.
        settings: Node settings (chunk size).
        replicate: Whether to push the file to peers.

    Returns:
        Root CID, file size and chunk count.
    """
    payload = await file.read()
    filename = file.filename or "upload.bin"
    cid, manifest = await ingest_file(payload, filename, store, settings.chunk_size)
    if replicate:
        background.add_task(network.push_file, payload, filename)
    return UploadResult(cid=cid, size=manifest.size, chunks=len(manifest.chunks))


@router.get(
    "/files/{cid}",
    tags=["files"],
    summary="Download a file by CID",
    responses={200: {"content": {"application/octet-stream": {}}}},
)
async def download_file(cid: str, store: StoreDep, network: NetworkDep) -> Response:
    """Assemble the file from local or replicated chunks and send it.

    Args:
        cid: Root (manifest) CID of the file.
        store: Local storage.
        network: Peer registry for missing pieces.

    Returns:
        Raw file bytes with a Content-Disposition header.
    """
    manifest = await resolve_manifest(cid, store, network)
    payload = await collect_file(manifest, store, network)
    disposition = f"attachment; filename*=UTF-8''{quote(manifest.filename)}"
    return Response(
        content=payload,
        media_type="application/octet-stream",
        headers={"Content-Disposition": disposition},
    )


@router.get("/manifests/{cid}", tags=["files"], summary="Get a manifest")
async def get_manifest(
    cid: str,
    store: StoreDep,
    network: NetworkDep,
    local: bool = Query(False, description="Serve only the local copy; used by peer lookups."),
) -> Manifest:
    """Return the manifest JSON for a root CID.

    Args:
        cid: Manifest content identifier.
        store: Local storage.
        network: Peer registry.
        local: Skip peer lookups when true.

    Returns:
        The manifest.
    """
    return await resolve_manifest(cid, store, network, allow_fetch=not local)


@router.get(
    "/blocks/{cid}",
    tags=["blocks"],
    summary="Get a single block",
    responses={200: {"content": {"application/octet-stream": {}}}},
)
async def get_block(cid: str, store: StoreDep) -> Response:
    """Serve a locally stored block to another node.

    Args:
        cid: Block content identifier.
        store: Local storage.

    Returns:
        Raw block bytes; 404 when this node does not have the block.
    """
    data = await store.get_block(cid)
    if data is None:
        raise HTTPException(status_code=404, detail=f"block {cid} not found")
    return Response(content=data, media_type="application/octet-stream")


@router.post("/peers", tags=["peers"], summary="Register a peer")
async def register_peer(body: PeerAddress, background: BackgroundTasks, network: NetworkDep) -> PeerList:
    """Accept an announcement from another node and gossip new addresses.

    Args:
        body: Address of the announcing node.
        background: Task queue for the gossip round.
        network: Peer registry.

    Returns:
        All peers known after the registration.
    """
    url = str(body.url).rstrip("/")
    if network.add(url):
        background.add_task(network.spread, url)
    return PeerList(peers=network.urls())


@router.get("/peers", tags=["peers"], summary="List known peers")
async def list_peers(network: NetworkDep) -> PeerList:
    """Show the current peer registry.

    Args:
        network: Peer registry.

    Returns:
        Known peer URLs.
    """
    return PeerList(peers=network.urls())


@router.get("/health", tags=["health"], summary="Liveness probe")
async def health() -> dict[str, str]:
    """Report that the service is up.

    Returns:
        A fixed status dict.
    """
    return {"status": "ok"}
