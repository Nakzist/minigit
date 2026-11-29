import os
import configparser
import hashlib
import zlib
import re

class GitRepository:
    def __init__(self, path, mkdir=False):
        self.worktree = path
        self.gitdir = os.path.join(path, ".git")

        if not (mkdir or os.path.isdir(self.gitdir)):
            raise Exception(f"Not a git repository: {path}")

        self.conf = configparser.ConfigParser()
        cf = repo_file(self, "config")

        if cf and os.path.exists(cf):
            self.conf.read([cf])
        elif not mkdir:
            raise Exception("Configuration file missing")

        if not mkdir:
            vers = int(self.conf.get("core", "repositoryformatversion"))
            if vers != 0:
                raise Exception(f"Unsupported repository format version {vers}")

def repo_path(repo, *path):
    return os.path.join(repo.gitdir, *path)

def repo_file(repo, *path):
    return repo_path(repo, *path)

def repo_dir(repo, *path, mkdir=False):
    path = repo_path(repo, *path)
    if os.path.exists(path):
        if os.path.isdir(path):
            return path
        raise Exception(f"Not a directory {path}")
    if mkdir:
        os.makedirs(path)
        return path
    return None

def repo_default_config():
    ret = configparser.ConfigParser()
    ret.add_section("core")
    ret.set("core", "repositoryformatversion", "0")
    ret.set("core", "filemode", "false")
    ret.set("core", "bare", "false")
    return ret

def repo_create(path):
    repo = GitRepository(path, mkdir=True)

    if os.path.exists(repo.worktree):
        if not os.path.isdir(repo.worktree):
            raise Exception(f"{path} is not a directory!")
        contents = os.listdir(repo.worktree)
        if len(contents) > 1 or (len(contents) == 1 and contents[0] != ".git"):
            raise Exception(f"{path} is not empty!")
    else:
        os.makedirs(repo.worktree)

    assert repo_dir(repo, "branches", mkdir=True)
    assert repo_dir(repo, "objects", mkdir=True)
    assert repo_dir(repo, "refs", "tags", mkdir=True)
    assert repo_dir(repo, "refs", "heads", mkdir=True)

    with open(repo_file(repo, "HEAD"), "w", encoding="utf-8") as f:
        f.write("ref: refs/heads/master\n")

    with open(repo_file(repo, "config"), "w", encoding="utf-8") as f:
        config = repo_default_config()
        config.write(f)

    return repo

def repo_find(path=".", required=True):
    path = os.path.realpath(path)

    if os.path.isdir(os.path.join(path, ".git")):
        return GitRepository(path)

    parent = os.path.realpath(os.path.join(path, ".."))

    if parent == path:
        if required:
            raise Exception("No git repository.")
        else:
            return None

    return repo_find(parent, required)

# --- Object Model ---

class GitObject:
    def __init__(self, data=None):
        if data is not None:
            self.deserialize(data)
        else:
            self.init()

    def serialize(self):
        raise NotImplementedError

    def deserialize(self, data):
        raise NotImplementedError

    def init(self):
        pass

class GitBlob(GitObject):
    fmt = b"blob"

    def serialize(self):
        return self.blobdata

    def deserialize(self, data):
        self.blobdata = data

def object_read(repo, sha):
    path = repo_file(repo, "objects", sha[0:2], sha[2:])

    if not os.path.isfile(path):
        return None

    with open(path, "rb") as f:
        raw = zlib.decompress(f.read())

    x = raw.find(b" ")
    fmt = raw[0:x]

    y = raw.find(b"\x00", x)
    size = int(raw[x:y].decode("ascii"))
    if size != len(raw) - y - 1:
        raise Exception(f"Malformed object {sha}: bad length")

    if fmt == b"blob":
        c = GitBlob
    elif fmt == b"commit":
        c = GitCommit
    elif fmt == b"tree":
        c = GitTree
    elif fmt == b"tag":
        c = GitTag
    else:
        raise Exception(f"Unknown type {fmt.decode('ascii')} for object {sha}")

    return c(raw[y + 1:])

def object_write(obj, repo=None):
    data = obj.serialize()
    result = obj.fmt + b" " + str(len(data)).encode("ascii") + b"\x00" + data
    sha = hashlib.sha1(result).hexdigest()

    if repo:
        path = repo_file(repo, "objects", sha[0:2], sha[2:])
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(zlib.compress(result))

    return sha

def object_hash(fd, fmt, repo=None):
    data = fd.read()
    if fmt == b"blob":
        obj = GitBlob(data)
    elif fmt == b"commit":
        obj = GitCommit(data)
    elif fmt == b"tree":
        obj = GitTree(data)
    elif fmt == b"tag":
        obj = GitTag(data)
    else:
        raise NotImplementedError(f"Unknown type {fmt}")
    return object_write(obj, repo)



# --- KVLM & Commits & Trees ---

def kvlm_parse(raw, start=0, dct=None):
    if dct is None:
        dct = dict()

    spc = raw.find(b" ", start)
    nl = raw.find(b"\n", start)

    if (spc < 0) or (nl < spc):
        assert nl == start
        dct[b""] = raw[start + 1:]
        return dct

    key = raw[start:spc]
    end = start
    while True:
        end = raw.find(b"\n", end + 1)
        if end == -1 or raw[end + 1] != ord(b" "):
            break

    value = raw[spc + 1:end].replace(b"\n ", b"\n")

    if key in dct:
        if type(dct[key]) == list:
            dct[key].append(value)
        else:
            dct[key] = [dct[key], value]
    else:
        dct[key] = value

    return kvlm_parse(raw, end + 1, dct)

def kvlm_serialize(kvlm):
    ret = b""

    for k in kvlm.keys():
        if k == b"":
            continue
        val = kvlm[k]
        if type(val) != list:
            val = [val]

        for v in val:
            ret += k + b" " + v.replace(b"\n", b"\n ") + b"\n"

    ret += b"\n" + kvlm[b""]
    return ret

class GitCommit(GitObject):
    fmt = b"commit"

    def deserialize(self, data):
        self.kvlm = kvlm_parse(data)

    def serialize(self):
        return kvlm_serialize(self.kvlm)

class GitTreeLeaf:
    def __init__(self, mode, path, sha):
        self.mode = mode
        self.path = path
        self.sha = sha

def tree_parse_one(raw, start=0):
    space = raw.find(b" ", start)
    assert space - start == 5 or space - start == 6

    mode = raw[start:space]
    if len(mode) == 5:
        mode = b"0" + mode

    y = raw.find(b"\x00", space)
    path = raw[space + 1:y]

    raw_sha = raw[y + 1:y + 21]
    sha = hex(int.from_bytes(raw_sha, "big"))[2:]
    sha = str(sha).zfill(40)

    return y + 21, GitTreeLeaf(mode, path, sha)

def tree_parse(raw):
    pos = 0
    max_len = len(raw)
    ret = list()
    while pos < max_len:
        pos, data = tree_parse_one(raw, pos)
        ret.append(data)
    return ret

# --- References, Tags & DAG Navigation ---

class GitTag(GitCommit):
    fmt = b"tag"

def ref_resolve(repo, ref):
    path = repo_file(repo, ref)
    if not os.path.isfile(path):
        return None

    with open(path, "r", encoding="utf-8") as fp:
        data = fp.read().strip()

    if data.startswith("ref: "):
        return ref_resolve(repo, data[5:])
    else:
        return data

def ref_list(repo, path=None):
    if path is None:
        path = repo_file(repo, "refs")
    ret = dict()
    for f in sorted(os.listdir(path)):
        can = os.path.join(path, f)
        if os.path.isdir(can):
            ret[f] = ref_list(repo, can)
        else:
            ret[f] = ref_resolve(repo, can[len(repo.gitdir) + 1:])
    return ret

def object_resolve(repo, name):
    candidates = list()
    hashRE = re.compile(r"^[0-9A-Fa-f]{4,40}$")
    
    if not name.strip():
        return None

    if name == "HEAD":
        found = ref_resolve(repo, "HEAD")
        if found:
            candidates.append(found)

    if hashRE.match(name):
        if len(name) == 40:
            return [name.lower()]
        
        prefix = name.lower()
        path = repo_dir(repo, "objects", prefix[0:2], mkdir=False)
        if path:
            rem = prefix[2:]
            for f in os.listdir(path):
                if f.startswith(rem):
                    candidates.append(prefix[0:2] + f)

    as_tag = ref_resolve(repo, "refs/tags/" + name)
    if as_tag:
        candidates.append(as_tag)

    as_branch = ref_resolve(repo, "refs/heads/" + name)
    if as_branch:
        candidates.append(as_branch)

    return candidates

# --- Index and Staging Area ---

class GitIndexEntry:
    def __init__(self, ctime=None, mtime=None, dev=0, ino=0, mode_type=0, mode_perms=0, uid=0, gid=0, fsize=0, sha=None, flag_assume_valid=False, flag_stage=0, name=b""):
        self.ctime = ctime # (sec, nsec)
        self.mtime = mtime # (sec, nsec)
        self.dev = dev
        self.ino = ino
        self.mode_type = mode_type # 4 bits: 1000 (regular), 1010 (symlink), 1110 (gitlink)
        self.mode_perms = mode_perms # 9 bits
        self.uid = uid
        self.gid = gid
        self.fsize = fsize
        self.sha = sha # 20 bytes
        self.flag_assume_valid = flag_assume_valid
        self.flag_stage = flag_stage
        self.name = name

class GitIndex:
    def __init__(self, entries=None):
        self.entries = entries if entries is not None else []

def index_read(repo):
    index_file = repo_file(repo, "index")
    if not os.path.exists(index_file):
        return GitIndex()

    with open(index_file, "rb") as f:
        raw = f.read()

    header = raw[0:12]
    signature = header[0:4]
    assert signature == b"DIRC"
    version = int.from_bytes(header[4:8], "big")
    assert version == 2
    count = int.from_bytes(header[8:12], "big")

    entries = []
    idx = 12
    for i in range(count):
        entry_start = idx
        ctime_s = int.from_bytes(raw[idx:idx+4], "big")
        ctime_ns = int.from_bytes(raw[idx+4:idx+8], "big")
        mtime_s = int.from_bytes(raw[idx+8:idx+12], "big")
        mtime_ns = int.from_bytes(raw[idx+12:idx+16], "big")
        dev = int.from_bytes(raw[idx+16:idx+20], "big")
        ino = int.from_bytes(raw[idx+20:idx+24], "big")
        mode = int.from_bytes(raw[idx+24:idx+28], "big")
        mode_type = mode >> 12
        mode_perms = mode & 0x1FF
        uid = int.from_bytes(raw[idx+28:idx+32], "big")
        gid = int.from_bytes(raw[idx+32:idx+36], "big")
        fsize = int.from_bytes(raw[idx+36:idx+40], "big")
        sha = raw[idx+40:idx+60]
        flags = int.from_bytes(raw[idx+60:idx+62], "big")
        flag_assume_valid = (flags & 0x8000) != 0
        flag_stage = (flags & 0x3000) >> 12
        name_length = flags & 0x0FFF

        idx += 62

        if name_length < 0xFFF:
            name_end = raw.find(b"\x00", idx)
            name = raw[idx:name_end]
            idx = name_end + 1
        else:
            name_end = raw.find(b"\x00", idx)
            name = raw[idx:name_end]
            idx = name_end + 1

        # Each entry is padded with NULs so its total length is a multiple of 8
        # (measured from the start of the entry, not from the file start).
        idx = entry_start + ((62 + len(name) + 8) // 8) * 8

        entries.append(GitIndexEntry(
            ctime=(ctime_s, ctime_ns), mtime=(mtime_s, mtime_ns),
            dev=dev, ino=ino, mode_type=mode_type, mode_perms=mode_perms,
            uid=uid, gid=gid, fsize=fsize, sha=sha,
            flag_assume_valid=flag_assume_valid, flag_stage=flag_stage, name=name
        ))

    return GitIndex(entries=entries)

def index_write(repo, index):
    index_file = repo_file(repo, "index")
    
    # Header
    raw = b"DIRC"
    raw += (2).to_bytes(4, "big")
    raw += len(index.entries).to_bytes(4, "big")

    # Entries
    for e in index.entries:
        raw += int(e.ctime[0] & 0xFFFFFFFF).to_bytes(4, "big")
        raw += int(e.ctime[1] & 0xFFFFFFFF).to_bytes(4, "big")
        raw += int(e.mtime[0] & 0xFFFFFFFF).to_bytes(4, "big")
        raw += int(e.mtime[1] & 0xFFFFFFFF).to_bytes(4, "big")
        raw += int(e.dev & 0xFFFFFFFF).to_bytes(4, "big")
        raw += int(e.ino & 0xFFFFFFFF).to_bytes(4, "big")
        mode = (e.mode_type << 12) | e.mode_perms
        raw += mode.to_bytes(4, "big")
        raw += int(e.uid & 0xFFFFFFFF).to_bytes(4, "big")
        raw += int(e.gid & 0xFFFFFFFF).to_bytes(4, "big")
        raw += int(e.fsize & 0xFFFFFFFF).to_bytes(4, "big")
        raw += e.sha
        
        flag_assume = 1 if e.flag_assume_valid else 0
        flags = (flag_assume << 15) | (e.flag_stage << 12) | min(len(e.name), 0xFFF)
        raw += flags.to_bytes(2, "big")
        
        raw += e.name
        # name + 1..8 NULs so the whole entry length is a multiple of 8
        total_len = ((62 + len(e.name) + 8) // 8) * 8
        raw += b"\x00" * (total_len - 62 - len(e.name))

    sha = hashlib.sha1(raw).digest()
    raw += sha

    with open(index_file, "wb") as f:
        f.write(raw)

def tree_from_index(repo, index):
    contents = dict()
    for e in index.entries:
        contents[e.name] = e

    # Simple single-level tree for now
    items = []
    for path, e in contents.items():
        mode = f"{(e.mode_type << 12) | e.mode_perms:o}".encode("ascii")
        items.append(GitTreeLeaf(mode, path, e.sha.hex()))

    tree = GitTree()
    tree.items = items
    return object_write(tree, repo)

def git_commit(repo, tree_sha, author, message):
    commit = GitCommit()
    commit.kvlm = dict()
    commit.kvlm[b"tree"] = tree_sha.encode("ascii")

    head = ref_resolve(repo, "HEAD")
    if head and not head.startswith("ref:"):
        commit.kvlm[b"parent"] = head.encode("ascii")

    commit.kvlm[b"author"] = author.encode("ascii")
    commit.kvlm[b"committer"] = author.encode("ascii")
    commit.kvlm[b""] = message.encode("utf-8")

    sha = object_write(commit, repo)

    # Update HEAD/branch
    # Read HEAD itself (not the resolved value): on the first commit the branch
    # file does not exist yet, but HEAD must keep pointing at it.
    with open(repo_file(repo, "HEAD"), "r", encoding="utf-8") as f:
        head_content = f.read().strip()

    if head_content.startswith("ref: "):
        branch_path = repo_file(repo, head_content[5:])
        os.makedirs(os.path.dirname(branch_path), exist_ok=True)
        with open(branch_path, "w", encoding="utf-8") as f:
            f.write(sha + "\n")
    else:
        with open(repo_file(repo, "HEAD"), "w", encoding="utf-8") as f:
            f.write(sha + "\n")

    return sha

def object_find(repo, name, fmt=None, follow=True):
    sha = object_resolve(repo, name)

    if not sha:
        raise Exception(f"No such reference {name}")

    if len(sha) > 1:
        raise Exception(f"Ambiguous reference {name}: Candidates are:\n - " + "\n - ".join(sha))

    sha = sha[0]

    if not fmt:
        return sha

    while True:
        obj = object_read(repo, sha)
        if obj.fmt == fmt:
            return sha

        if not follow:
            return None

        if obj.fmt == b"tag":
            sha = obj.kvlm[b"object"].decode("ascii")
        elif obj.fmt == b"commit" and fmt == b"tree":
            sha = obj.kvlm[b"tree"].decode("ascii")
        else:
            return None


def tree_serialize(obj):
    obj.items.sort(key=lambda x: x.path + (b"/" if x.mode.startswith(b"04") else b""))
    ret = b""
    for i in obj.items:
        ret += i.mode
        ret += b" "
        ret += i.path
        ret += b"\x00"
        sha = int(i.sha, 16)
        ret += sha.to_bytes(20, byteorder="big")
    return ret

class GitTree(GitObject):
    fmt = b"tree"

    def deserialize(self, data):
        self.items = tree_parse(data)

    def serialize(self):
        return tree_serialize(self)

def tree_checkout(repo, tree, path):
    for i in tree.items:
        obj = object_read(repo, i.sha)
        dest = os.path.join(path, i.path.decode("utf-8"))
        if obj.fmt == b"tree":
            os.makedirs(dest, exist_ok=True)
            tree_checkout(repo, obj, dest)
        elif obj.fmt == b"blob":
            os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
            with open(dest, "wb") as f:
                f.write(obj.blobdata)
