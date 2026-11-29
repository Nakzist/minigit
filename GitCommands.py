import os
import sys
from LibMiniGit import (
    repo_create, repo_find, object_hash, object_read, object_write,
    GitBlob, GitTree, tree_checkout, ref_resolve, ref_list, object_resolve, object_find, GitTag,
    index_read, index_write, GitIndexEntry, tree_from_index, git_commit, repo_file, repo_path
)

def current_branch(repo):
    with open(repo_file(repo, "HEAD"), "r", encoding="utf-8") as f:
        head = f.read().strip()
    if head.startswith("ref: refs/heads/"):
        return head[len("ref: refs/heads/"):]
    return "HEAD (detached)"

def cmd_init(args):
    repo_create(args.path)
    print(f"Initialized empty MiniGit repository in {os.path.abspath(args.path)}")

def cmd_cat_file(args):
    repo = repo_find()
    obj = object_read(repo, args.object)
    if obj is None:
        raise Exception(f"Object {args.object} not found")
    
    if isinstance(obj, GitBlob):
        sys.stdout.buffer.write(obj.blobdata)
    else:
        raise NotImplementedError(f"cat-file not implemented for this object type")

def cmd_hash_object(args):
    repo = repo_find(required=False) if args.write else None
    with open(args.path, "rb") as fd:
        sha = object_hash(fd, args.type.encode("ascii"), repo)
        print(sha)

def cmd_ls_tree(args):
    repo = repo_find()
    obj = object_read(repo, object_find(repo, args.object, b"tree"))
    if not isinstance(obj, GitTree):
        raise Exception("Object is not a tree")
    
    for item in obj.items:
        obj_type = "tree" if item.mode.startswith(b"04") else "blob"
        print(f"{item.mode.decode('ascii').zfill(6)} {obj_type} {item.sha}\t{item.path.decode('utf-8')}")

def cmd_checkout(args):
    repo = repo_find()
    obj = object_read(repo, object_find(repo, args.commit))
    if obj.fmt == b"commit":
        tree = object_read(repo, obj.kvlm[b"tree"].decode("ascii"))
    elif obj.fmt == b"tree":
        tree = obj
    else:
        raise Exception(f"Not a commit or tree object: {args.commit}")

    if os.path.exists(args.path):
        if not os.path.isdir(args.path):
            raise Exception(f"Not a directory {args.path}")
        if os.listdir(args.path):
            raise Exception(f"Directory {args.path} is not empty!")
    else:
        os.makedirs(args.path)

    tree_checkout(repo, tree, args.path)
    print(f"Checked out {args.commit} to {args.path}")

def show_ref_recursive(repo, path, prefix=""):
    for f in sorted(os.listdir(path)):
        can = os.path.join(path, f)
        if os.path.isdir(can):
            show_ref_recursive(repo, can, prefix + f + "/")
        else:
            ref = prefix + f
            sha = ref_resolve(repo, ref)
            print(f"{sha} {ref}")

def cmd_show_ref(args):
    repo = repo_find()
    show_ref_recursive(repo, repo_file(repo, "refs"), "refs/")

def cmd_tag(args):
    repo = repo_find()
    if args.name:
        # Create tag
        if os.path.exists(repo_path(repo, "refs", "tags", args.name)):
            raise Exception(f"tag '{args.name}' already exists")
        sha = object_find(repo, args.object or "HEAD")
        if args.annotated:
            tag = GitTag()
            tag.kvlm = dict()
            tag.kvlm[b"object"] = sha.encode("ascii")
            tag.kvlm[b"type"] = b"commit"
            tag.kvlm[b"tag"] = args.name.encode("ascii")
            tag.kvlm[b"tagger"] = b"MiniGit <minigit@system> 0 +0000"
            tag.kvlm[b""] = b"Annotated tag"
            tag_sha = object_write(tag, repo)
            ref_path = repo_file(repo, "refs", "tags", args.name)
            with open(ref_path, "w", encoding="utf-8") as f:
                f.write(tag_sha + "\n")
        else:
            ref_path = repo_file(repo, "refs", "tags", args.name)
            with open(ref_path, "w", encoding="utf-8") as f:
                f.write(sha + "\n")
    else:
        # List tags
        refs = ref_list(repo, repo_file(repo, "refs", "tags"))
        for k in refs:
            print(k)

def cmd_rev_parse(args):
    repo = repo_find()
    sha = object_find(repo, args.name, args.type.encode("ascii") if args.type else None)
    print(sha)

def cmd_log(args):
    repo = repo_find()
    try:
        sha = object_find(repo, args.commit)
    except Exception:
        sha = None

    if not sha:
        print("fatal: your current branch does not have any commits yet")
        return

    print(f"digraph minigit_log {{")
    seen = set()
    
    def log_recurse(s):
        if not s or s in seen:
            return
        seen.add(s)
        obj = object_read(repo, s)
        if not obj or obj.fmt != b"commit":
            return
        
        msg = obj.kvlm[b""].decode("utf-8").strip().replace("\n", " ")
        print(f"  c_{s} [label=\"{s[0:7]}: {msg}\"];")
        
        if b"parent" in obj.kvlm:
            parents = obj.kvlm[b"parent"]
            if type(parents) != list:
                parents = [parents]
            for p in parents:
                p_sha = p.decode("ascii")
                print(f"  c_{s} -> c_{p_sha};")
                log_recurse(p_sha)

    log_recurse(sha)
    print(f"}}")

def cmd_add(args):
    repo = repo_find()
    index = index_read(repo)
    
    abs_path = os.path.abspath(args.path)
    if not os.path.isfile(abs_path):
        raise Exception(f"pathspec '{args.path}' did not match any file")
    rel_path = os.path.relpath(abs_path, repo.worktree).replace(os.sep, "/").encode("utf-8")

    with open(abs_path, "rb") as fd:
        sha = object_hash(fd, b"blob", repo)

    st = os.stat(abs_path)
    
    ctime_s = st.st_ctime_ns // 10**9
    ctime_ns = st.st_ctime_ns % 10**9
    mtime_s = st.st_mtime_ns // 10**9
    mtime_ns = st.st_mtime_ns % 10**9

    index.entries = [e for e in index.entries if e.name != rel_path]

    entry = GitIndexEntry(
        ctime=(ctime_s, ctime_ns), mtime=(mtime_s, mtime_ns),
        dev=st.st_dev & 0xFFFFFFFF, ino=st.st_ino & 0xFFFFFFFF,
        mode_type=0b1000, mode_perms=0o644,
        uid=st.st_uid & 0xFFFFFFFF, gid=st.st_gid & 0xFFFFFFFF,
        fsize=st.st_size & 0xFFFFFFFF,
        sha=bytes.fromhex(sha), flag_assume_valid=False, flag_stage=0, name=rel_path
    )
    index.entries.append(entry)
    index_write(repo, index)
    print(f"Added {args.path} to staging area")

def cmd_rm(args):
    repo = repo_find()
    index = index_read(repo)
    abs_path = os.path.abspath(args.path)
    rel_path = os.path.relpath(abs_path, repo.worktree).replace(os.sep, "/").encode("utf-8")

    index.entries = [e for e in index.entries if e.name != rel_path]
    index_write(repo, index)
    print(f"Removed {args.path} from index")

def cmd_ls_files(args):
    repo = repo_find()
    index = index_read(repo)
    for e in index.entries:
        print(e.name.decode("utf-8"))

def cmd_status(args):
    repo = repo_find()
    index = index_read(repo)
    print(f"On branch {current_branch(repo)}")
    print("Changes staged for commit:")
    for e in index.entries:
        print(f"\tnew file:   {e.name.decode('utf-8')}")

def cmd_commit(args):
    repo = repo_find()
    index = index_read(repo)
    if not index.entries:
        print("nothing to commit (create/copy files and use \"minigit add\" to track)")
        return

    tree_sha = tree_from_index(repo, index)
    
    head_sha = ref_resolve(repo, "HEAD")
    head_tree_sha = None
    if head_sha and not head_sha.startswith("ref:"):
        head_commit = object_read(repo, head_sha)
        if head_commit and head_commit.fmt == b"commit":
            head_tree_sha = head_commit.kvlm.get(b"tree", b"").decode("ascii")

    if head_tree_sha == tree_sha:
        print("nothing to commit, working tree clean")
        return

    sha = git_commit(repo, tree_sha, "MiniGit User <minigit@user>", args.message)
    print(f"[{current_branch(repo)} {sha[:7]}] {args.message}")





