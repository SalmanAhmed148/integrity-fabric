"""
storage.py - IPFS Storage Module for Integrity Fabric

This module provides integration with IPFS (InterPlanetary File System)
for decentralized storage of digital evidence files.

Author: Integrity Fabric Team
Version: 1.0.0
"""

import os
import tempfile
from typing import Optional, Dict, Any, Union
from pathlib import Path
import json


class IPFSStorage:
    """
    A class to handle file storage and retrieval from IPFS.
    
    IPFS uses content-addressing, meaning files are identified by their
    content hash (CID) rather than location. This ensures:
    - Tamper-evident storage (content cannot change without CID changing)
    - Decentralized access (files available from any IPFS node)
    - Deduplication (identical files share the same CID)
    """
    
    def __init__(self, host: str = 'localhost', port: int = 5001):
        """
        Initialize IPFS storage connection.
        
        Args:
            host: IPFS node hostname (default: 'ipfs' for Docker)
            port: IPFS API port (default: 5001)
        """
        self.host = host
        self.port = port
        self.base_url = f"/dns/{host}/tcp/{port}/http"
        self._client = None
    
    def _get_client(self):
        """
        Lazy initialization of IPFS client.
        
        Returns:
            ipfshttpclient.Client: IPFS client instance
        """
        if self._client is None:
            try:
                import ipfshttpclient
                self._client = ipfshttpclient.connect(self.base_url)
            except ImportError:
                raise ImportError(
                    "ipfshttpclient not installed. "
                    "Install with: pip install ipfshttpclient"
                )
            except Exception as e:
                raise ConnectionError(
                    f"Cannot connect to IPFS at {self.host}:{self.port}. "
                    f"Ensure IPFS node is running. Error: {e}"
                )
        return self._client
    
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
        
        client = self._get_client()
        
        try:
            # Add file to IPFS
            result = client.add(str(file_path))
            
            # Handle both single file and directory results
            if hasattr(result, 'as_json'):
                r = result.as_json()
                cid = r['Hash']
                size = r['Size']
            elif isinstance(result, dict):
                cid = result['Hash']
                size = result['Size']
            elif isinstance(result, list) and len(result) > 0:
                cid = result[-1]['Hash']
                size = result[-1]['Size']
            else:
                cid = result['Hash']
                size = result['Size']
            
            # Pin the file to prevent garbage collection
            if pin:
                client.pin.add(cid)
            
            return {
                'cid': cid,
                'size': int(size),
                'size_human': self._format_size(int(size)),
                'file_name': file_path.name,
                'file_path': str(file_path.absolute()),
                'pinned': pin
            }
            
        except Exception as e:
            raise ConnectionError(f"Failed to upload to IPFS: {str(e)}")
    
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
        
        client = self._get_client()
        output_path = Path(output_path)
        
        try:
            # Get file from IPFS
            client.get(cid, target=str(output_path.parent))
            
            # The file is downloaded as a directory named by CID
            # Move it to the desired output path
            downloaded = output_path.parent / cid
            if downloaded.exists():
                if output_path.exists():
                    output_path.unlink()
                downloaded.rename(output_path)
            
            file_size = output_path.stat().st_size if output_path.exists() else 0
            
            return {
                'cid': cid,
                'output_path': str(output_path.absolute()),
                'file_size': file_size,
                'size_human': self._format_size(file_size)
            }
            
        except Exception as e:
            raise ConnectionError(f"Failed to download from IPFS: {str(e)}")
    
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
        
        client = self._get_client()
        
        try:
            return client.cat(cid)
        except Exception as e:
            raise ConnectionError(f"Failed to retrieve content from IPFS: {str(e)}")
    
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
        
        client = self._get_client()
        
        try:
            client.pin.add(cid)
            return True
        except Exception as e:
            raise ConnectionError(f"Failed to pin file: {str(e)}")
    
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
        
        client = self._get_client()
        
        try:
            client.pin.rm(cid)
            return True
        except Exception as e:
            raise ConnectionError(f"Failed to unpin file: {str(e)}")
    
    def list_pins(self) -> list:
        """
        List all pinned CIDs.
        
        Returns:
            list: List of pinned CIDs
        """
        client = self._get_client()
        
        try:
            pins = client.pin.ls(type='recursive')
            return [pin['Hash'] for pin in pins.get('Keys', [])]
        except Exception as e:
            raise ConnectionError(f"Failed to list pins: {str(e)}")
    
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
        
        client = self._get_client()
        
        try:
            # Get file stats
            stats = client.object.stat(cid)
            
            return {
                'cid': cid,
                'cumulative_size': stats.get('CumulativeSize', 0),
                'num_links': stats.get('NumLinks', 0),
                'block_size': stats.get('BlockSize', 0),
                'links_size': stats.get('LinksSize', 0),
                'data_size': stats.get('DataSize', 0),
            }
        except Exception as e:
            raise ConnectionError(f"Failed to get file info: {str(e)}")
    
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
        except:
            return False
    
    def test_connection(self) -> Dict[str, Any]:
        """
        Test connection to IPFS node.
        
        Returns:
            dict: Connection status and node info
        """
        try:
            client = self._get_client()
            version = client.version()
            id_info = client.id()
            
            return {
                'connected': True,
                'version': version.get('Version', 'unknown'),
                'node_id': id_info.get('ID', 'unknown'),
                'addresses': id_info.get('Addresses', []),
                'public_key': id_info.get('PublicKey', '')[:50] + '...' if id_info.get('PublicKey') else None
            }
        except Exception as e:
            return {
                'connected': False,
                'error': str(e)
            }
    
    @staticmethod
    def _format_size(size_bytes: int) -> str:
        """Convert bytes to human-readable format."""
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.2f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.2f} PB"
    
    def close(self):
        """Close IPFS client connection."""
        if self._client:
            try:
                self._client.close()
            except:
                pass
            self._client = None
    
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
    
    # Test connection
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