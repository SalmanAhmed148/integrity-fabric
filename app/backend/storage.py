"""
storage.py - IPFS Storage Module for Integrity Fabric (direct Kubo HTTP API)

REPLACES the old ipfshttpclient-based implementation. ipfshttpclient
(py-ipfs-http-client) has been unmaintained since ~2021 and is
incompatible with modern Kubo daemons (v0.15+) - connections get reset by
the server even though the exact same underlying API works fine when hit
directly (e.g. via curl, which is exactly what start-node.sh's readiness
checks already do successfully). This version talks to Kubo's HTTP RPC
API directly using `requests`, so it's using the same code path that's
already proven to work against this Kubo version.

One Kubo API quirk carried through this whole module: ALL Kubo RPC
endpoints are POST, even for "read" operations like /api/v0/id or
/api/v0/cat.

Author: Integrity Fabric Team
Version: 2.0.0 (Semester 8 - direct HTTP API)
"""

import os
from typing import Optional, Dict, Any
from pathlib import Path

import requests


class IPFSStorage:
    """
    A class to handle file storage and retrieval from IPFS via Kubo's
    HTTP RPC API directly (no ipfshttpclient dependency).

    IPFS uses content-addressing, meaning files are identified by their
    content hash (CID) rather than location. This ensures:
    - Tamper-evident storage (content cannot change without CID changing)
    - Decentralized access (files available from any IPFS node)
    - Deduplication (identical files share the same CID)
    """

    def __init__(self, host: str = 'localhost', port: int = 5001, timeout: int = 30):
        """
        Initialize IPFS storage connection.

        Args:
            host: IPFS node hostname
            port: IPFS API port (default: 5001)
            timeout: Per-request timeout in seconds
        """
        self.host = host
        self.port = port
        self.base_url = f"http://{host}:{port}/api/v0"
        self.timeout = timeout

    def _post(self, endpoint: str, params: Optional[dict] = None, files=None, stream: bool = False):
        """
        Low-level helper: POST to a Kubo API endpoint, raising a clear
        ConnectionError on any network/HTTP-level failure.
        """
        url = f"{self.base_url}/{endpoint}"
        try:
            resp = requests.post(url, params=params, files=files, timeout=self.timeout, stream=stream)
            resp.raise_for_status()
            return resp
        except requests.exceptions.RequestException as e:
            raise ConnectionError(
                f"Cannot reach IPFS API at {self.host}:{self.port} "
                f"(endpoint: {endpoint}). Ensure the IPFS node is running. Error: {e}"
            )

    def upload_file(self, file_path: str, pin: bool = True) -> Dict[str, Any]:
        """
        Upload a file to IPFS.

        Args:
            file_path: Path to the file to upload
            pin: Whether to pin the file (prevent garbage collection)

        Returns:
            dict: Contains CID, size, and other metadata

        Raises:
            FileNotFoundError: If file doesn't exist
            ConnectionError: If IPFS is not reachable
        """
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        with open(file_path, 'rb') as f:
            files = {'file': (file_path.name, f)}
            resp = self._post('add', params={'pin': 'true' if pin else 'false'}, files=files)

        result = resp.json()
        cid = result['Hash']
        size = int(result['Size'])

        return {
            'cid': cid,
            'size': size,
            'size_human': self._format_size(size),
            'file_name': file_path.name,
            'file_path': str(file_path.absolute()),
            'pinned': pin
        }

    def download_file(self, cid: str, output_path: str) -> Dict[str, Any]:
        """
        Download a file from IPFS using its CID.

        Args:
            cid: IPFS Content Identifier
            output_path: Path where file should be saved

        Returns:
            dict: Contains output path and file info
        """
        if not cid:
            raise ValueError("CID cannot be empty")

        output_path = Path(output_path)
        resp = self._post('cat', params={'arg': cid}, stream=True)

        with open(output_path, 'wb') as f:
            for chunk in resp.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)

        file_size = output_path.stat().st_size if output_path.exists() else 0

        return {
            'cid': cid,
            'output_path': str(output_path.absolute()),
            'file_size': file_size,
            'size_human': self._format_size(file_size)
        }

    def retrieve_content(self, cid: str) -> bytes:
        """
        Retrieve file content from IPFS as bytes.

        Args:
            cid: IPFS Content Identifier

        Returns:
            bytes: File content
        """
        if not cid:
            raise ValueError("CID cannot be empty")

        resp = self._post('cat', params={'arg': cid})
        return resp.content

    def pin_file(self, cid: str) -> bool:
        """
        Pin a file to prevent garbage collection.

        Args:
            cid: IPFS Content Identifier to pin

        Returns:
            bool: True if successful
        """
        if not cid:
            raise ValueError("CID cannot be empty")

        self._post('pin/add', params={'arg': cid})
        return True

    def unpin_file(self, cid: str) -> bool:
        """
        Unpin a file (may be garbage collected).

        Args:
            cid: IPFS Content Identifier to unpin

        Returns:
            bool: True if successful
        """
        if not cid:
            raise ValueError("CID cannot be empty")

        self._post('pin/rm', params={'arg': cid})
        return True

    def list_pins(self) -> list:
        """
        List all pinned CIDs.

        Returns:
            list: List of pinned CIDs
        """
        resp = self._post('pin/ls', params={'type': 'recursive'})
        data = resp.json()
        return list(data.get('Keys', {}).keys())

    def get_file_info(self, cid: str) -> Dict[str, Any]:
        """
        Get information about a file in IPFS.

        Args:
            cid: IPFS Content Identifier

        Returns:
            dict: File information including size
        """
        if not cid:
            raise ValueError("CID cannot be empty")

        resp = self._post('object/stat', params={'arg': cid})
        stats = resp.json()

        return {
            'cid': cid,
            'cumulative_size': stats.get('CumulativeSize', 0),
            'num_links': stats.get('NumLinks', 0),
            'block_size': stats.get('BlockSize', 0),
            'links_size': stats.get('LinksSize', 0),
            'data_size': stats.get('DataSize', 0),
        }

    def is_available(self, cid: str) -> bool:
        """
        Check if a CID is available in IPFS.

        Args:
            cid: IPFS Content Identifier

        Returns:
            bool: True if available
        """
        try:
            self.get_file_info(cid)
            return True
        except Exception:
            return False

    def test_connection(self) -> Dict[str, Any]:
        """
        Test connection to IPFS node.

        Returns:
            dict: Connection status and node info
        """
        try:
            version_data = self._post('version').json()
            id_data = self._post('id').json()

            return {
                'connected': True,
                'version': version_data.get('Version', 'unknown'),
                'node_id': id_data.get('ID', 'unknown'),
                'addresses': id_data.get('Addresses', []),
                'public_key': (id_data.get('PublicKey', '')[:50] + '...') if id_data.get('PublicKey') else None
            }
        except Exception as e:
            return {
                'connected': False,
                'error': str(e)
            }

    @staticmethod
    def _format_size(size_bytes) -> str:
        """Convert bytes to human-readable format."""
        size_bytes = float(size_bytes)
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.2f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.2f} PB"

    def close(self):
        """No persistent connection/session is held between calls - nothing to close."""
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# Convenience functions
def upload_to_ipfs(file_path: str, pin: bool = True) -> str:
    """
    Convenience function to upload a file to IPFS.

    Args:
        file_path: Path to the file
        pin: Whether to pin the file

    Returns:
        str: CID of the uploaded file
    """
    storage = IPFSStorage()
    result = storage.upload_file(file_path, pin)
    return result['cid']


def download_from_ipfs(cid: str, output_path: str) -> str:
    """
    Convenience function to download a file from IPFS.

    Args:
        cid: IPFS Content Identifier
        output_path: Where to save the file

    Returns:
        str: Path to downloaded file
    """
    storage = IPFSStorage()
    result = storage.download_file(cid, output_path)
    return result['output_path']


if __name__ == "__main__":
    # Test when run directly
    import sys

    storage = IPFSStorage()

    print("Testing IPFS connection...")
    conn = storage.test_connection()
    if conn['connected']:
        print(f"✓ Connected to IPFS v{conn['version']}")
        print(f"  Node ID: {conn['node_id'][:20]}...")
    else:
        print(f"✗ Connection failed: {conn.get('error')}")
        sys.exit(1)

    if len(sys.argv) > 2 and sys.argv[1] == 'upload':
        file_path = sys.argv[2]
        try:
            print(f"\nUploading {file_path} to IPFS...")
            result = storage.upload_file(file_path)
            print(f"\n{'='*60}")
            print("UPLOAD SUCCESSFUL")
            print(f"{'='*60}")
            print(f"CID: {result['cid']}")
            print(f"Size: {result['size_human']}")
            print(f"Pinned: {result['pinned']}")
            print(f"{'='*60}\n")
        except Exception as e:
            print(f"Error: {e}")

    elif len(sys.argv) > 3 and sys.argv[1] == 'download':
        cid = sys.argv[2]
        output = sys.argv[3]
        try:
            print(f"\nDownloading CID {cid}...")
            result = storage.download_file(cid, output)
            print(f"\n{'='*60}")
            print("DOWNLOAD SUCCESSFUL")
            print(f"{'='*60}")
            print(f"Saved to: {result['output_path']}")
            print(f"Size: {result['size_human']}")
            print(f"{'='*60}\n")
        except Exception as e:
            print(f"Error: {e}")

    else:
        print("\nUsage:")
        print("  python storage.py upload <file_path>")
        print("  python storage.py download <cid> <output_path>")