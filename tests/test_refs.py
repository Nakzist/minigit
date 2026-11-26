import os
import tempfile
import unittest

from LibMiniGit import (
    GitRepository, repo_create, ref_resolve, ref_list, object_write, GitBlob, GitTag, repo_file
)

class TestRefsAndTags(unittest.TestCase):
    def test_ref_resolve_head(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = repo_create(tmpdir)
            # Create refs/heads/master file with a fake commit hash
            master_path = repo_file(repo, "refs", "heads", "master")
            os.makedirs(os.path.dirname(master_path), exist_ok=True)
            with open(master_path, "w", encoding="utf-8") as f:
                f.write("0123456789012345678901234567890123456789\n")

            ref = ref_resolve(repo, "HEAD")
            self.assertEqual(ref, "0123456789012345678901234567890123456789")

    def test_tag_object(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = repo_create(tmpdir)
            tag = GitTag()
            tag.kvlm = {
                b"object": b"0123456789012345678901234567890123456789",
                b"type": b"commit",
                b"tag": b"v1.0",
                b"tagger": b"Test <test@test.com> 0 +0000",
                b"": b"Release v1.0"
            }
            sha = object_write(tag, repo)
            self.assertEqual(len(sha), 40)

if __name__ == "__main__":
    unittest.main()

