"""
test_hasher.py - Unit tests for the hasher module

Author: Integrity Fabric Team
Version: 1.0.0
"""

import unittest
import tempfile
import os
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.backend.hasher import FileHasher, calculate_hash, verify_file, hash_string


class TestFileHasher(unittest.TestCase):
    """Test cases for FileHasher class."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.hasher = FileHasher()
        
        # Create temporary test files
        self.temp_dir = tempfile.mkdtemp()
        self.test_file = Path(self.temp_dir) / 'test.txt'
        self.test_content = b"Hello, Integrity Fabric!"
        
        with open(self.test_file, 'wb') as f:
            f.write(self.test_content)
    
    def tearDown(self):
        """Clean up test fixtures."""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def test_calculate_hash(self):
        """Test hash calculation."""
        hash_value = self.hasher.calculate_hash(self.test_file)
        
        # SHA-256 should be 64 hex characters
        self.assertEqual(len(hash_value), 64)
        
        # Should only contain hex characters
        self.assertTrue(all(c in '0123456789abcdef' for c in hash_value.lower()))
    
    def test_hash_consistency(self):
        """Test that same file produces same hash."""
        hash1 = self.hasher.calculate_hash(self.test_file)
        hash2 = self.hasher.calculate_hash(self.test_file)
        
        self.assertEqual(hash1, hash2)
    
    def test_hash_changes_with_content(self):
        """Test that different content produces different hash."""
        hash1 = self.hasher.calculate_hash(self.test_file)
        
        # Modify file
        with open(self.test_file, 'wb') as f:
            f.write(b"Modified content")
        
        hash2 = self.hasher.calculate_hash(self.test_file)
        
        self.assertNotEqual(hash1, hash2)
    
    def test_verify_file(self):
        """Test file verification."""
        hash_value = self.hasher.calculate_hash(self.test_file)
        
        # Should verify correctly
        self.assertTrue(self.hasher.verify_file(self.test_file, hash_value))
        
        # Should fail with wrong hash
        self.assertFalse(self.hasher.verify_file(self.test_file, '0' * 64))
    
    def test_hash_string(self):
        """Test string hashing."""
        hash1 = self.hasher.hash_string("test")
        hash2 = self.hasher.hash_string("test")
        hash3 = self.hasher.hash_string("different")
        
        # Same string should produce same hash
        self.assertEqual(hash1, hash2)
        
        # Different string should produce different hash
        self.assertNotEqual(hash1, hash3)
    
    def test_is_valid_hash(self):
        """Test hash validation."""
        # Valid hash
        self.assertTrue(self.hasher.is_valid_hash('a' * 64))
        
        # Invalid hashes
        self.assertFalse(self.hasher.is_valid_hash(''))  # Empty
        self.assertFalse(self.hasher.is_valid_hash('a' * 63))  # Too short
        self.assertFalse(self.hasher.is_valid_hash('a' * 65))  # Too long
        self.assertFalse(self.hasher.is_valid_hash('g' * 64))  # Invalid character
    
    def test_file_not_found(self):
        """Test handling of non-existent file."""
        with self.assertRaises(FileNotFoundError):
            self.hasher.calculate_hash('/nonexistent/file.txt')
    
    def test_empty_path(self):
        """Test handling of empty path."""
        with self.assertRaises(ValueError):
            self.hasher.calculate_hash('')


class TestConvenienceFunctions(unittest.TestCase):
    """Test convenience functions."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.temp_dir = tempfile.mkdtemp()
        self.test_file = Path(self.temp_dir) / 'test.txt'
        
        with open(self.test_file, 'wb') as f:
            f.write(b"Test content")
    
    def tearDown(self):
        """Clean up test fixtures."""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def test_calculate_hash_function(self):
        """Test calculate_hash convenience function."""
        hash_value = calculate_hash(self.test_file)
        
        self.assertEqual(len(hash_value), 64)
    
    def test_verify_file_function(self):
        """Test verify_file convenience function."""
        hash_value = calculate_hash(self.test_file)
        
        self.assertTrue(verify_file(self.test_file, hash_value))
        self.assertFalse(verify_file(self.test_file, '0' * 64))
    
    def test_hash_string_function(self):
        """Test hash_string convenience function."""
        hash_value = hash_string("test")
        
        self.assertEqual(len(hash_value), 64)


if __name__ == '__main__':
    unittest.main()