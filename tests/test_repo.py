import os
import tempfile
import unittest

from LibMiniGit import GitRepository, repo_create, repo_find, repo_path

class TestRepoArchitecture(unittest.TestCase):
    def test_repo_create_and_structure(self):
        self.assertIsNotNone(GitRepository, "LibMiniGit.GitRepository must be implemented")
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = repo_create(tmpdir)
            self.assertTrue(os.path.isdir(repo.worktree))
            self.assertTrue(os.path.isdir(repo.gitdir))
            self.assertTrue(os.path.isdir(repo_path(repo, "objects")))
            self.assertTrue(os.path.isdir(repo_path(repo, "refs", "tags")))
            self.assertTrue(os.path.isdir(repo_path(repo, "refs", "heads")))
            
            head_path = repo_path(repo, "HEAD")
            self.assertTrue(os.path.isfile(head_path))
            with open(head_path, "r", encoding="utf-8") as f:
                self.assertEqual(f.read().strip(), "ref: refs/heads/master")

            config_path = repo_path(repo, "config")
            self.assertTrue(os.path.isfile(config_path))

    def test_repo_find(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = repo_create(tmpdir)
            sub_dir = os.path.join(tmpdir, "a", "b", "c")
            os.makedirs(sub_dir)
            
            found = repo_find(sub_dir)
            self.assertEqual(os.path.realpath(found.worktree), os.path.realpath(tmpdir))

if __name__ == "__main__":
    unittest.main()

