"""Application entry point and lifecycle for the ipfs-node service."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

import httpx
from fastapi import FastAPI
from psycopg_pool import AsyncConnectionPool

from .config import Settings
from .peers import PeerNetwork
from .routes import router
from .storage import BlockStore

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Open the DB pool, wire dependencies, run the peer announcer.

    Args:
        app: Application being started.

    Yields:
        Once, while background resources stay alive.
    """
    settings = Settings.from_env()
    pool = AsyncConnectionPool(settings.database_url, min_size=1, max_size=8, open=False)
    await pool.open(wait=True, timeout=30.0)
    store = BlockStore(pool)
    await store.init_schema()
    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=5.0)) as client:
        network = PeerNetwork(settings.self_url, client, seed=settings.peer)
        app.state.store = store
        app.state.network = network
        app.state.settings = settings
        announcer = asyncio.create_task(network.announce_forever())
        try:
            yield
        finally:
            announcer.cancel()
            with suppress(asyncio.CancelledError):
                await announcer
            await pool.close()


app = FastAPI(
    title="ipfs-node",
    description="Simplified IPFS node: content-addressed blocks, manifests and peer replication.",
    version="1.0.0",
    lifespan=lifespan,
)
app.include_router(router)
