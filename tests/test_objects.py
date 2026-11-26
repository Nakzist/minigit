import os
import tempfile
import unittest

from LibMiniGit import GitRepository, repo_create, object_write, object_read, GitBlob, object_hash

class TestObjects(unittest.TestCase):
    def test_blob_serialize_and_hash(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = repo_create(tmpdir)
            
            data = b"Hello, MiniGit Blob Test!\n"
            blob = GitBlob(data)
            
            # Serialize blob payload
            serialized = blob.serialize()
            self.assertEqual(serialized, data)
            
            # Hash & Write
            sha = object_write(blob, repo)
            self.assertEqual(len(sha), 40)
            
            # Read back
            obj = object_read(repo, sha)
            self.assertIsInstance(obj, GitBlob)
            self.assertEqual(obj.blobdata, data)

    def test_object_hash_utility(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = repo_create(tmpdir)
            test_file = os.path.join(tmpdir, "test.txt")
            with open(test_file, "wb") as f:
                f.write(b"some content")
                
            sha = object_hash(open(test_file, "rb"), b"blob", repo)
            self.assertEqual(len(sha), 40)
            
            obj = object_read(repo, sha)
            self.assertEqual(obj.blobdata, b"some content")

if __name__ == "__main__":
    unittest.main()

