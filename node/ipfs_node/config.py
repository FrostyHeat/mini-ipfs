"""Environment-based configuration for the node."""

import os
from dataclasses import dataclass

from .chunking import DEFAULT_CHUNK_SIZE


@dataclass(frozen=True)
class Settings:
    """Runtime settings of a single node."""

    database_url: str
    self_url: str
    peer: str | None
    chunk_size: int

    @classmethod
    def from_env(cls) -> "Settings":
        """Read settings from environment variables.

        Returns:
            Parsed settings; IPFS_PEER and IPFS_CHUNK_SIZE are optional.
        """
        return cls(
            database_url=os.environ["IPFS_DATABASE_URL"],
            self_url=os.environ["IPFS_SELF_URL"].rstrip("/"),
            peer=(os.environ.get("IPFS_PEER") or "").rstrip("/") or None,
            chunk_size=int(os.environ.get("IPFS_CHUNK_SIZE", DEFAULT_CHUNK_SIZE)),
        )
