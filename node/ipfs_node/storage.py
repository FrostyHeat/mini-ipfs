"""Postgres persistence for blocks and manifests."""

from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from .chunking import Manifest


class BlockStore:
    """Data-access layer over two tables: blocks and manifests."""

    def __init__(self, pool: AsyncConnectionPool) -> None:
        """Wrap an opened connection pool.

        Args:
            pool: Async pool pointing at the node database.
        """
        self._pool = pool

    async def init_schema(self) -> None:
        """Create tables if they do not exist yet.

        Returns:
            None.
        """
        async with self._pool.connection() as conn:
            await conn.execute(
                "CREATE TABLE IF NOT EXISTS blocks ("
                "cid TEXT PRIMARY KEY, data BYTEA NOT NULL)"
            )
            await conn.execute(
                "CREATE TABLE IF NOT EXISTS manifests ("
                "cid TEXT PRIMARY KEY, body JSONB NOT NULL)"
            )

    async def put_block(self, cid: str, data: bytes) -> None:
        """Store a block, ignoring duplicates.

        Args:
            cid: Content identifier of the block.
            data: Raw block bytes.

        Returns:
            None.
        """
        async with self._pool.connection() as conn:
            await conn.execute(
                "INSERT INTO blocks (cid, data) VALUES (%s, %s) "
                "ON CONFLICT (cid) DO NOTHING",
                (cid, data),
            )

    async def get_block(self, cid: str) -> bytes | None:
        """Look up a block in the local database.

        Args:
            cid: Content identifier to look for.

        Returns:
            Block bytes, or None when this node does not have it.
        """
        async with self._pool.connection() as conn:
            cur = await conn.execute("SELECT data FROM blocks WHERE cid = %s", (cid,))
            row = await cur.fetchone()
        return bytes(row[0]) if row else None

    async def put_manifest(self, cid: str, manifest: Manifest) -> None:
        """Store a manifest under its own CID.

        Args:
            cid: Manifest content identifier.
            manifest: Manifest to persist.

        Returns:
            None.
        """
        async with self._pool.connection() as conn:
            await conn.execute(
                "INSERT INTO manifests (cid, body) VALUES (%s, %s) "
                "ON CONFLICT (cid) DO NOTHING",
                (cid, Jsonb(manifest.model_dump())),
            )

    async def get_manifest(self, cid: str) -> Manifest | None:
        """Look up a manifest in the local database.

        Args:
            cid: Manifest content identifier.

        Returns:
            The manifest, or None when it is not stored here.
        """
        async with self._pool.connection() as conn:
            cur = await conn.execute("SELECT body FROM manifests WHERE cid = %s", (cid,))
            row = await cur.fetchone()
        return Manifest.model_validate(row[0]) if row else None
