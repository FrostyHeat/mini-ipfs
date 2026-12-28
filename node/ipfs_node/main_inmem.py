"""Альтернативная точка входа: запуск ноды в памяти (без PostgreSQL)."""

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

import httpx
from fastapi import FastAPI

from .chunking import DEFAULT_CHUNK_SIZE, Manifest
from .peers import PeerNetwork
from .routes import router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

class InMemoryBlockStore:
    """Замена BlockStore на оперативную память."""
    def __init__(self) -> None:
        self._blocks: dict[str, bytes] = {}
        self._manifests: dict[str, Manifest] = {}

    async def init_schema(self) -> None:
        pass  # В памяти таблицы создавать не нужно

    async def put_block(self, cid: str, data: bytes) -> None:
        self._blocks[cid] = data

    async def get_block(self, cid: str) -> bytes | None:
        return self._blocks.get(cid)

    async def put_manifest(self, cid: str, manifest: Manifest) -> None:
        self._manifests[cid] = manifest

    async def get_manifest(self, cid: str) -> Manifest | None:
        return self._manifests.get(cid)

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    self_url = os.environ.get("IPFS_SELF_URL", "http://127.0.0.1:8001").rstrip("/")
    peer_url = (os.environ.get("IPFS_PEER") or "").rstrip("/") or None
    chunk_size = int(os.environ.get("IPFS_CHUNK_SIZE", DEFAULT_CHUNK_SIZE))
    
    # Используем наше in-memory хранилище вместо PostgreSQL
    store = InMemoryBlockStore()
    await store.init_schema()
    
    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=5.0)) as client:
        network = PeerNetwork(self_url, client, seed=peer_url)
        app.state.store = store
        app.state.network = network
        app.state.settings = type('Settings', (), {
            'self_url': self_url, 
            'peer': peer_url, 
            'chunk_size': chunk_size
        })()
        
        announcer = asyncio.create_task(network.announce_forever())
        try:
            yield
        finally:
            announcer.cancel()
            with suppress(asyncio.CancelledError):
                await announcer

app = FastAPI(
    title="ipfs-node (In-Memory)",
    description="Упрощенная IPFS нода с хранением в памяти (для демонстрации без БД).",
    version="1.0.0",
    lifespan=lifespan,
)
app.include_router(router)