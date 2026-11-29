"""SEN4013 V&V test cases for MiniGit (black-box / functional + edge cases).
Each test id (TC-xx) maps to a row in the presentation. Tests that expose real
defects are intentionally written against the *expected* (correct) behaviour,
so a FAIL means the defect is confirmed in the implementation."""
import contextlib
import io
import os
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

import LibMiniGit as L
import MiniGit


def run_cli(cwd, *argv):
    """Run MiniGit.main in-process inside cwd; return (stdout, exception)."""
    old = os.getcwd()
    os.chdir(cwd)
    buf = io.StringIO()
    exc = None
    try:
        with contextlib.redirect_stdout(buf):
            MiniGit.main(list(argv))
    except SystemExit as e:  # argparse errors
        exc = e
    except Exception as e:
        exc = e
    finally:
        os.chdir(old)
    return buf.getvalue(), exc


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.realpath(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def write(self, name, text="x\n"):
        p = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", newline="\n") as f:
            f.write(text)
        return p

    def init_repo(self):
        run_cli(self.dir, "init", ".")
        return L.GitRepository(self.dir)


# ---------------- Functional: repository ----------------
class TestRepo(Base):
    def test_TC01_init_creates_structure(self):
        out, exc = run_cli(self.dir, "init", ".")
        self.assertIsNone(exc)
        for p in ["HEAD", "config", "objects", os.path.join("refs", "heads"), os.path.join("refs", "tags")]:
            self.assertTrue(os.path.exists(os.path.join(self.dir, ".git", p)), p)

    def test_TC02_init_rejects_non_empty_dir(self):  # boundary: non-empty
        self.write("keep.txt")
        _, exc = run_cli(self.dir, "init", ".")
        self.assertIsInstance(exc, (Exception, SystemExit))  # CLI now exits with "fatal: ..." (status 1)

    def test_TC03_repo_find_from_subdirectory(self):
        self.init_repo()
        sub = os.path.join(self.dir, "a", "b")
        os.makedirs(sub)
        self.assertEqual(os.path.realpath(L.repo_find(sub).worktree), self.dir)

    def test_TC04_repo_find_outside_repo(self):  # error guessing
        self.assertIsNone(L.repo_find(self.dir, required=False))
        with self.assertRaises(Exception):
            L.repo_find(self.dir)

    def test_TC05_unsupported_format_version(self):
        repo = self.init_repo()
        cfg = os.path.join(repo.gitdir, "config")
        with open(cfg, "w") as f:
            f.write("[core]\nrepositoryformatversion = 1\n")
        with self.assertRaises(Exception):
            L.GitRepository(self.dir)


# ---------------- Functional: object database ----------------
class TestObjects(Base):
    def test_TC06_blob_hash_matches_real_git(self):  # oracle: git hash-object
        p = self.write("h.txt", "hello\n")
        out, exc = run_cli(self.dir, "hash-object", p)
        self.assertEqual(out.strip(), "ce013625030ba8dba906f756967f9e9ca394464a")

    def test_TC07_write_read_roundtrip_and_dedup(self):
        repo = self.init_repo()
        a = L.object_write(L.GitBlob(b"data"), repo)
        b = L.object_write(L.GitBlob(b"data"), repo)
        self.assertEqual(a, b)
        self.assertEqual(L.object_read(repo, a).blobdata, b"data")

    def test_TC08_empty_blob(self):  # boundary: size 0
        repo = self.init_repo()
        sha = L.object_write(L.GitBlob(b""), repo)
        self.assertEqual(sha, "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391")
        self.assertEqual(L.object_read(repo, sha).blobdata, b"")

    def test_TC09_read_missing_object(self):
        repo = self.init_repo()
        self.assertIsNone(L.object_read(repo, "0" * 40))

    def test_TC10_corrupt_length_detected(self):
        import zlib
        repo = self.init_repo()
        sha = L.object_write(L.GitBlob(b"abc"), repo)
        path = L.repo_file(repo, "objects", sha[:2], sha[2:])
        with open(path, "wb") as f:
            f.write(zlib.compress(b"blob 99\x00abc"))
        with self.assertRaises(Exception):
            L.object_read(repo, sha)

    def test_TC11_unknown_object_type(self):
        import zlib
        repo = self.init_repo()
        sha = "ab" + "c" * 38
        path = L.repo_file(repo, "objects", sha[:2], sha[2:])
        os.makedirs(os.path.dirname(path))
        with open(path, "wb") as f:
            f.write(zlib.compress(b"foo 3\x00abc"))
        with self.assertRaises(Exception):
            L.object_read(repo, sha)

    def test_TC12_cat_file_blob(self):
        self.init_repo()
        p = self.write("c.txt", "content")
        sha, _ = run_cli(self.dir, "hash-object", "-w", p)
        buf = io.BytesIO()
        old = sys.stdout
        class W:  # capture sys.stdout.buffer
            buffer = buf
            def write(self, s): pass
            def flush(self): pass
        sys.stdout = W()
        os.chdir(self.dir)
        try:
            MiniGit.main(["cat-file", "blob", sha.strip()])
        finally:
            sys.stdout = old
            os.chdir(ROOT)
        self.assertEqual(buf.getvalue(), b"content")

    def test_TC13_cat_file_commit_supported(self):  # requirement: all 4 types in CLI choices
        self.init_repo()
        self.write("f.txt")
        run_cli(self.dir, "add", "f.txt")
        run_cli(self.dir, "commit", "-m", "m")
        repo = L.GitRepository(self.dir)
        head = L.ref_resolve(repo, "HEAD")
        _, exc = run_cli(self.dir, "cat-file", "commit", head)
        self.assertIsNone(exc)


# ---------------- Functional: references ----------------
class TestRefs(Base):
    def test_TC14_object_resolve_empty_name(self):  # boundary: empty
        repo = self.init_repo()
        self.assertIsNone(L.object_resolve(repo, "   "))

    def test_TC15_object_resolve_short_hash_prefix(self):
        repo = self.init_repo()
        sha = L.object_write(L.GitBlob(b"zzz"), repo)
        self.assertEqual(L.object_resolve(repo, sha[:6]), [sha])

    def test_TC16_object_resolve_unknown_name(self):
        repo = self.init_repo()
        self.assertEqual(L.object_resolve(repo, "nope"), [])

    def test_TC17_object_find_returns_sha(self):  # CLI rev-parse depends on it
        repo = self.init_repo()
        sha = L.object_write(L.GitBlob(b"yyy"), repo)
        self.assertEqual(L.object_find(repo, sha), sha)

    def test_TC18_tag_lightweight_and_list(self):
        self.init_repo()
        self.write("f.txt")
        run_cli(self.dir, "add", "f.txt")
        run_cli(self.dir, "commit", "-m", "m")
        _, exc = run_cli(self.dir, "tag", "v1")
        self.assertIsNone(exc)
        out, exc = run_cli(self.dir, "tag")
        self.assertIsNone(exc)
        self.assertIn("v1", out)

    def test_TC19_show_ref_lists_branch(self):
        self.init_repo()
        self.write("f.txt")
        run_cli(self.dir, "add", "f.txt")
        run_cli(self.dir, "commit", "-m", "m")
        out, exc = run_cli(self.dir, "show-ref")
        self.assertIsNone(exc)
        self.assertIn("refs/heads/master", out)


# ---------------- Functional: index / staging ----------------
def entry(name, sha_hex="01" * 20):
    return L.GitIndexEntry(ctime=(1, 2), mtime=(3, 4), dev=1, ino=2, mode_type=0o1000,
                           mode_perms=0o644, uid=0, gid=0, fsize=5,
                           sha=bytes.fromhex(sha_hex), name=name)


class TestIndex(Base):
    def _roundtrip(self, names):
        repo = self.init_repo()
        idx = L.GitIndex([entry(n) for n in names])
        L.index_write(repo, idx)
        return [e.name for e in L.index_read(repo).entries]

    def test_TC20_index_one_entry(self):
        self.assertEqual(self._roundtrip([b"a.txt"]), [b"a.txt"])

    def test_TC21_index_two_entries(self):
        self.assertEqual(self._roundtrip([b"a.txt", b"b.txt"]), [b"a.txt", b"b.txt"])

    def test_TC22_index_many_names_varied_lengths(self):  # boundary: name length mod 8
        names = [b"a", b"bb", b"ccc", b"dddddddd", b"eeeeeeeeeeeeeee"]
        self.assertEqual(self._roundtrip(names), names)

    def test_TC23_index_empty(self):  # boundary: zero entries
        self.assertEqual(self._roundtrip([]), [])

    def test_TC24_add_then_ls_files_two_files(self):
        self.init_repo()
        self.write("a.txt", "a")
        self.write("b.txt", "b")
        run_cli(self.dir, "add", "a.txt")
        run_cli(self.dir, "add", "b.txt")
        out, _ = run_cli(self.dir, "ls-files")
        self.assertEqual(sorted(out.split()), ["a.txt", "b.txt"])

    def test_TC25_add_same_file_twice_no_duplicate(self):
        self.init_repo()
        self.write("a.txt", "a")
        run_cli(self.dir, "add", "a.txt")
        run_cli(self.dir, "add", "a.txt")
        out, _ = run_cli(self.dir, "ls-files")
        self.assertEqual(out.split(), ["a.txt"])

    def test_TC26_rm_removes_from_index(self):
        self.init_repo()
        self.write("a.txt", "a")
        run_cli(self.dir, "add", "a.txt")
        run_cli(self.dir, "rm", "a.txt")
        out, _ = run_cli(self.dir, "ls-files")
        self.assertEqual(out.split(), [])


# ---------------- Functional: commit workflow ----------------
class TestCommit(Base):
    def _commit(self, name, text, msg):
        self.write(name, text)
        run_cli(self.dir, "add", name)
        return run_cli(self.dir, "commit", "-m", msg)

    def test_TC27_commit_empty_index(self):
        self.init_repo()
        out, _ = run_cli(self.dir, "commit", "-m", "x")
        self.assertIn("nothing to commit", out)

    def test_TC28_first_commit_creates_branch_ref(self):  # HEAD must stay symbolic
        self.init_repo()
        self._commit("a.txt", "a", "first")
        with open(os.path.join(self.dir, ".git", "HEAD")) as f:
            head = f.read().strip()
        self.assertEqual(head, "ref: refs/heads/master")
        self.assertTrue(os.path.exists(os.path.join(self.dir, ".git", "refs", "heads", "master")))

    def test_TC29_commit_object_has_tree_and_message(self):
        repo = self.init_repo()
        self._commit("a.txt", "a", "first")
        sha = L.ref_resolve(repo, "HEAD")
        obj = L.object_read(repo, sha)
        self.assertEqual(obj.fmt, b"commit")
        self.assertIn(b"tree", obj.kvlm)
        self.assertEqual(obj.kvlm[b""], b"first")

    def test_TC30_second_commit_has_parent(self):
        repo = self.init_repo()
        self._commit("a.txt", "a", "first")
        first = L.ref_resolve(repo, "HEAD")
        self._commit("a.txt", "a2", "second")
        second = L.ref_resolve(repo, "HEAD")
        self.assertNotEqual(first, second)
        self.assertEqual(L.object_read(repo, second).kvlm.get(b"parent"), first.encode())

    def test_TC31_unchanged_tree_not_recommitted(self):
        self.init_repo()
        self._commit("a.txt", "a", "first")
        out, _ = run_cli(self.dir, "commit", "-m", "again")
        self.assertIn("nothing to commit", out)

    def test_TC32_rev_parse_head_after_commit(self):
        self.init_repo()
        self._commit("a.txt", "a", "first")
        out, exc = run_cli(self.dir, "rev-parse", "HEAD")
        self.assertRegex(out.strip(), r"^[0-9a-f]{40}$")

    def test_TC33_log_after_two_commits(self):
        self.init_repo()
        self._commit("a.txt", "a", "first")
        self._commit("a.txt", "b", "second")
        out, exc = run_cli(self.dir, "log")
        self.assertIn("digraph", out)
        self.assertIn("first", out)
        self.assertIn("second", out)

    def test_TC34_log_empty_repo(self):
        self.init_repo()
        out, _ = run_cli(self.dir, "log")
        self.assertIn("does not have any commits", out)

    def test_TC35_commit_requires_message(self):  # argparse validation
        self.init_repo()
        _, exc = run_cli(self.dir, "commit")
        self.assertIsInstance(exc, SystemExit)

    def test_TC36_checkout_restores_files(self):
        self.init_repo()
        self._commit("a.txt", "hello", "first")
        repo = L.GitRepository(self.dir)
        head = L.ref_resolve(repo, "HEAD")
        dest = os.path.join(self.dir, "out")
        _, exc = run_cli(self.dir, "checkout", head, dest)
        self.assertIsNone(exc)
        with open(os.path.join(dest, "a.txt")) as f:
            self.assertEqual(f.read(), "hello")

    def test_TC37_checkout_non_empty_dir_rejected(self):
        self.init_repo()
        self._commit("a.txt", "hello", "first")
        repo = L.GitRepository(self.dir)
        head = L.ref_resolve(repo, "HEAD")
        _, exc = run_cli(self.dir, "checkout", head, self.dir)
        self.assertIsInstance(exc, (Exception, SystemExit))  # CLI now exits with "fatal: ..." (status 1)

    def test_TC38_nested_path_creates_subtree(self):
        repo = self.init_repo()
        self.write(os.path.join("dir", "f.txt"), "n")
        run_cli(self.dir, "add", os.path.join("dir", "f.txt"))
        run_cli(self.dir, "commit", "-m", "nested")
        head = L.ref_resolve(repo, "HEAD")
        commit = L.object_read(repo, head)
        tree = L.object_read(repo, commit.kvlm[b"tree"].decode())
        names = [i.path for i in tree.items]
        self.assertEqual(names, [b"dir"])  # a real subtree "dir", not "dir/f.txt"

    def test_TC39_status_reports_modified_file(self):
        self.init_repo()
        self._commit("a.txt", "a", "first")
        self.write("a.txt", "changed")
        out, _ = run_cli(self.dir, "status")
        self.assertIn("modified", out.lower())


# ---------------- Data format units ----------------
class TestFormats(unittest.TestCase):
    def test_TC40_kvlm_multiline_and_repeated_keys(self):
        raw = (b"tree abc\nparent p1\nparent p2\ngpgsig line1\n line2\n\nmsg")
        d = L.kvlm_parse(raw)
        self.assertEqual(d[b"parent"], [b"p1", b"p2"])
        self.assertEqual(d[b"gpgsig"], b"line1\nline2")
        self.assertEqual(L.kvlm_serialize(d), raw)

    def test_TC41_tree_serialize_parse_roundtrip_and_order(self):
        t = L.GitTree()
        t.items = [L.GitTreeLeaf(b"100644", b"b.txt", "ab" * 20),
                   L.GitTreeLeaf(b"040000", b"a", "cd" * 20)]
        data = t.serialize()
        items = L.tree_parse(data)
        self.assertEqual(len(items), 2)
        self.assertEqual({i.path for i in items}, {b"a", b"b.txt"})
        self.assertEqual(items[0].mode, b"040000")

    def test_TC42_tree_sha_zero_padded(self):  # boundary: SHA with leading zeros
        t = L.GitTree()
        t.items = [L.GitTreeLeaf(b"100644", b"z", "00" * 19 + "01")]
        items = L.tree_parse(t.serialize())
        self.assertEqual(items[0].sha, "00" * 19 + "01")


if __name__ == "__main__":
    unittest.main(verbosity=2)
