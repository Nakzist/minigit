import os
import tempfile
import unittest

from LibMiniGit import (
    GitRepository, repo_create, object_write, object_read,
    kvlm_parse, kvlm_serialize, GitCommit, GitTree, GitTreeLeaf, tree_checkout
)

class TestTreesAndCommits(unittest.TestCase):
    def test_kvlm_parse_and_serialize(self):
        raw_commit = (
            b"tree b4142a20b721e51f49e49e29a39f6004b7b25207\n"
            b"author John Doe <john@example.com> 1600000000 +0000\n"
            b"committer Jane Doe <jane@example.com> 1600000000 +0000\n"
            b"\n"
            b"Initial commit\n"
        )
        parsed = kvlm_parse(raw_commit)
        self.assertIn(b"tree", parsed)
        self.assertIn(b"author", parsed)
        self.assertIn(b"", parsed) # message
        self.assertEqual(parsed[b""], b"Initial commit\n")

        serialized = kvlm_serialize(parsed)
        self.assertEqual(kvlm_parse(serialized), parsed)

    def test_commit_object(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = repo_create(tmpdir)
            commit = GitCommit()
            commit.kvlm = {
                b"tree": b"0123456789012345678901234567890123456789",
                b"author": b"Test <test@test.com> 0 +0000",
                b"committer": b"Test <test@test.com> 0 +0000",
                b"": b"Test commit"
            }
            sha = object_write(commit, repo)
            self.assertEqual(len(sha), 40)

            obj = object_read(repo, sha)
            self.assertIsInstance(obj, GitCommit)
            self.assertEqual(obj.kvlm[b""], b"Test commit")

    def test_tree_serialize_and_parse(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = repo_create(tmpdir)
            tree = GitTree()
            tree.items = [
                GitTreeLeaf(b"100644", b"hello.txt", "0123456789012345678901234567890123456789")
            ]
            sha = object_write(tree, repo)
            self.assertEqual(len(sha), 40)

            obj = object_read(repo, sha)
            self.assertIsInstance(obj, GitTree)
            self.assertEqual(len(obj.items), 1)
            self.assertEqual(obj.items[0].path, b"hello.txt")

    def test_empty_log_and_commit(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = repo_create(tmpdir)
            from GitCommands import cmd_log, cmd_commit
            
            class Args:
                commit = "HEAD"
                message = "test"
            
            orig_cwd = os.getcwd()
            try:
                os.chdir(repo.worktree)
                cmd_log(Args())
                cmd_commit(Args())
            finally:
                os.chdir(orig_cwd)


if __name__ == "__main__":
    unittest.main()


