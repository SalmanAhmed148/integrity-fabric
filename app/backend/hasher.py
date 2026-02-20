"""
hasher.py - File Hashing Module for Integrity Fabric

This module provides SHA-256 cryptographic hashing for digital evidence files.
It creates unique digital fingerprints that can be used to verify file integrity.

Author: Integrity Fabric Team
Version: 1.0.0
"""

import hashlib
import os
from typing import Optional, Tuple
from pathlib import Path


class FileHasher:
    """
    A class to handle cryptographic hashing of files using SHA-256.
    
    SHA-256 produces a 64-character hexadecimal string that serves as a
    unique fingerprint for any file. Even a single bit change in the file
    will produce a completely different hash.
    """
    
    def __init__(self, chunk_size: int = 4096):
        """
        Initialize the FileHasher.
        
        Args:
            chunk_size: Size of chunks to read at a time (default 4KB)
        """
        self.chunk_size = chunk_size
        self.algorithm = hashlib.sha256
    
    def calculate_hash(self, file_path: str) -> str:
        """
        Calculate SHA-256 hash of a file.
        
        This method reads the file in chunks to handle large files efficiently
        without loading the entire file into memory.
        
        Args:
            file_path: Path to the file to hash
            
        Returns:
            str: 64-character hexadecimal SHA-256 hash
            
        Raises:
            FileNotFoundError: If file doesn't exist
            PermissionError: If file cannot be read
            ValueError: If file_path is empty
        """
        if not file_path:
            raise ValueError("File path cannot be empty")
        
        file_path = Path(file_path)
        
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        
        if not file_path.is_file():
            raise ValueError(f"Path is not a file: {file_path}")
        
        sha256_hash = self.algorithm()
        
        try:
            with open(file_path, 'rb') as f:
                # Read file in chunks to handle large files
                for chunk in iter(lambda: f.read(self.chunk_size), b''):
                    sha256_hash.update(chunk)
        except PermissionError:
            raise PermissionError(f"Cannot read file (permission denied): {file_path}")
        except Exception as e:
            raise IOError(f"Error reading file {file_path}: {str(e)}")
        
        return sha256_hash.hexdigest()
    
    def calculate_hash_with_metadata(self, file_path: str) -> dict:
        """
        Calculate hash and return with file metadata.
        
        Args:
            file_path: Path to the file
            
        Returns:
            dict: Contains hash, file size, file name, and timestamp
        """
        file_path = Path(file_path)
        file_hash = self.calculate_hash(file_path)
        
        stat = file_path.stat()
        
        return {
            'hash': file_hash,
            'file_name': file_path.name,
            'file_path': str(file_path.absolute()),
            'file_size': stat.st_size,
            'file_size_human': self._format_file_size(stat.st_size),
            'modified_time': stat.st_mtime,
            'algorithm': 'SHA-256'
        }
    
    def verify_file(self, file_path: str, expected_hash: str) -> bool:
        """
        Verify if a file's hash matches the expected hash.
        
        Args:
            file_path: Path to the file to verify
            expected_hash: Expected SHA-256 hash
            
        Returns:
            bool: True if hashes match, False otherwise
        """
        try:
            actual_hash = self.calculate_hash(file_path)
            # Case-insensitive comparison
            return actual_hash.lower() == expected_hash.lower()
        except Exception:
            return False
    
    def hash_bytes(self, data: bytes) -> str:
        """
        Calculate SHA-256 hash of raw bytes.
        
        Args:
            data: Raw bytes to hash
            
        Returns:
            str: 64-character hexadecimal SHA-256 hash
        """
        return self.algorithm(data).hexdigest()
    
    def hash_string(self, text: str) -> str:
        """
        Calculate SHA-256 hash of a string.
        
        Args:
            text: String to hash
            
        Returns:
            str: 64-character hexadecimal SHA-256 hash
        """
        return self.hash_bytes(text.encode('utf-8'))
    
    def compare_files(self, file1_path: str, file2_path: str) -> bool:
        """
        Compare two files by their hashes.
        
        Args:
            file1_path: Path to first file
            file2_path: Path to second file
            
        Returns:
            bool: True if files are identical, False otherwise
        """
        try:
            hash1 = self.calculate_hash(file1_path)
            hash2 = self.calculate_hash(file2_path)
            return hash1 == hash2
        except Exception as e:
            raise ValueError(f"Error comparing files: {str(e)}")
    
    @staticmethod
    def _format_file_size(size_bytes: int) -> str:
        """
        Convert bytes to human-readable format.
        
        Args:
            size_bytes: Size in bytes
            
        Returns:
            str: Human-readable size (e.g., "1.5 MB")
        """
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.2f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.2f} PB"
    
    def is_valid_hash(self, hash_string: str) -> bool:
        """
        Check if a string is a valid SHA-256 hash format.
        
        Args:
            hash_string: String to validate
            
        Returns:
            bool: True if valid SHA-256 format
        """
        if not hash_string:
            return False
        
        # SHA-256 hash is 64 hexadecimal characters
        if len(hash_string) != 64:
            return False
        
        try:
            int(hash_string, 16)
            return True
        except ValueError:
            return False


# Convenience functions for direct usage
def calculate_hash(file_path: str) -> str:
    """
    Convenience function to calculate SHA-256 hash of a file.
    
    Args:
        file_path: Path to the file
        
    Returns:
        str: 64-character hexadecimal SHA-256 hash
    """
    hasher = FileHasher()
    return hasher.calculate_hash(file_path)


def verify_file(file_path: str, expected_hash: str) -> bool:
    """
    Convenience function to verify a file against expected hash.
    
    Args:
        file_path: Path to the file
        expected_hash: Expected SHA-256 hash
        
    Returns:
        bool: True if hashes match
    """
    hasher = FileHasher()
    return hasher.verify_file(file_path, expected_hash)


def hash_string(text: str) -> str:
    """
    Convenience function to hash a string.
    
    Args:
        text: String to hash
        
    Returns:
        str: SHA-256 hash
    """
    hasher = FileHasher()
    return hasher.hash_string(text)


if __name__ == "__main__":
    # Simple test when run directly
    import sys
    
    if len(sys.argv) > 1:
        test_file = sys.argv[1]
        try:
            hasher = FileHasher()
            result = hasher.calculate_hash_with_metadata(test_file)
            print(f"\n{'='*60}")
            print("FILE HASH RESULT")
            print(f"{'='*60}")
            print(f"File: {result['file_name']}")
            print(f"Path: {result['file_path']}")
            print(f"Size: {result['file_size_human']} ({result['file_size']:,} bytes)")
            print(f"Algorithm: {result['algorithm']}")
            print(f"Hash: {result['hash']}")
            print(f"{'='*60}\n")
        except Exception as e:
            print(f"Error: {e}")
    else:
        print("Usage: python hasher.py <file_path>")