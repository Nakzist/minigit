import os
import tempfile
import unittest

from LibMiniGit import (
    GitRepository, repo_create, GitIndex, index_read, index_write, GitIndexEntry
)

class TestIndex(unittest.TestCase):
    def test_index_read_write(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = repo_create(tmpdir)
            
            index = GitIndex()
            # Add entry with large inode (exceeding 32 bits, e.g. 2**33 + 123)
            large_ino = (2**33 + 123) & 0xFFFFFFFF
            entry = GitIndexEntry(
                ctime=(0, 0), mtime=(0, 0), dev=0, ino=large_ino, mode_type=0o1000,
                mode_perms=0o644, uid=0, gid=0, fsize=12,
                sha=bytes.fromhex("0123456789012345678901234567890123456789"),
                flag_assume_valid=False, flag_stage=0, name=b"hello.txt"
            )
            index.entries.append(entry)
            index_write(repo, index)

            read_index = index_read(repo)
            self.assertEqual(len(read_index.entries), 1)
            self.assertEqual(read_index.entries[0].name, b"hello.txt")

if __name__ == "__main__":
    unittest.main()

