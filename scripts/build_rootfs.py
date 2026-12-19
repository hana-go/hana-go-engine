#!/usr/bin/env python3
"""Build rootfs.payload from ubuntu-base + Node + a linux hana-server tree.

Streams the base and Node tarballs member by member so modes / uid / gid /
symlinks survive (unpacking on Windows would flatten them). Everything lands
under a top-level `ubuntu/`.

Example (arm64):

  python3 scripts/build_rootfs.py \\
    --base raw/ubuntu-base-24.04.3-base-arm64.tar.gz \\
    --node raw/node-v24.23.0-linux-arm64.tar.xz \\
    --server hana-server \\
    --out rootfs-arm64.payload \\
    --version 1.5.118-beta \\
    --sha256 4348a3a88efb93130b7de0c2375777288796faad189959c605b56aca6ea8b358 \\
    --platform-arch linux-arm64
"""
from __future__ import annotations

import argparse
import datetime
import io
import json
import os
import sys
import tarfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DEFAULT_HANA_LICENSE = os.path.join(REPO, "licenses", "HanaAgent-LICENSE.txt")
DEFAULT_DNS = "223.5.5.5,119.29.29.29"


def dir_info(name, mtime, mode=0o755):
    ti = tarfile.TarInfo(name)
    ti.type = tarfile.DIRTYPE
    ti.mode = mode
    ti.mtime = mtime
    ti.uid = 0
    ti.gid = 0
    ti.uname = "root"
    ti.gname = "root"
    return ti


def file_info(name, size, mtime, mode=0o644):
    ti = tarfile.TarInfo(name)
    ti.size = size
    ti.mode = mode
    ti.mtime = mtime
    ti.uid = 0
    ti.gid = 0
    ti.uname = "root"
    ti.gname = "root"
    return ti


def link_info(name, linkname, mtime):
    ti = tarfile.TarInfo(name)
    ti.type = tarfile.SYMTYPE
    ti.linkname = linkname
    ti.mode = 0o777
    ti.mtime = mtime
    ti.uid = 0
    ti.gid = 0
    ti.uname = "root"
    ti.gname = "root"
    return ti


def sanitize(m):
    m.uid = 0
    m.gid = 0
    m.uname = "root"
    m.gname = "root"


def clean_name(name):
    name = name.rstrip("/")
    while name.startswith("./"):
        name = name[2:]
    return name


def node_prefix(path):
    """Top-level directory inside the Node tarball (e.g. node-v24.23.0-linux-arm64/)."""
    with tarfile.open(path, "r:*") as tf:
        for m in tf:
            name = clean_name(m.name)
            if name in ("", "."):
                continue
            return name.split("/")[0] + "/"
    raise SystemExit(f"empty node tarball: {path}")


def validate_inputs(args):
    if not os.path.isfile(args.base):
        raise SystemExit(f"--base not found: {args.base}")
    if not os.path.isfile(args.node):
        raise SystemExit(f"--node not found: {args.node}")
    if not os.path.isdir(args.server):
        raise SystemExit(f"--server is not a directory: {args.server}")
    for needed in ("bootstrap.js", "node_modules"):
        if not os.path.exists(os.path.join(args.server, needed)):
            raise SystemExit(f"--server lacks {needed}: {args.server}")
    out = os.path.abspath(args.out)
    for src in (args.base, args.node):
        if out == os.path.abspath(src):
            raise SystemExit("--out must not overwrite an input")
    if not args.no_hana_license:
        lic = args.hana_license or DEFAULT_HANA_LICENSE
        if not os.path.isfile(lic):
            raise SystemExit(f"HanaAgent license text not found: {lic} "
                             "(pass --hana-license, or --no-hana-license to skip)")


def build(args):
    now = int(time.time())
    activated_at = args.activated_at or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    count = {"base": 0, "node": 0, "server": 0}
    broken_hardlinks = []
    notes = []
    posix = os.name != "nt"
    skip_top = {s.strip() for s in args.skip_top.split(",") if s.strip()}
    top = node_prefix(args.node).rstrip("/")
    prefix = top + "/"

    with tarfile.open(args.out, "w|gz") as tout:
        # ---- 1. ubuntu-base ----
        hardlinks = []
        with tarfile.open(args.base, "r|*") as tin:
            for m in tin:
                name = clean_name(m.name)
                if not name or name == ".":
                    continue
                if name == "etc/resolv.conf":
                    continue  # our own copy is appended at the end
                if m.islnk():
                    # Android app processes can't create hard links (toybox tar:
                    # "can't link: Permission denied"), so materialize each
                    # hardlink as a full copy in a second pass.
                    hardlinks.append((name, clean_name(m.linkname), m.mode, m.mtime))
                    continue
                m.name = "ubuntu/" + name
                sanitize(m)
                if m.isfile():
                    tout.addfile(m, tin.extractfile(m))
                else:
                    tout.addfile(m)
                count["base"] += 1

        if hardlinks:
            with tarfile.open(args.base, "r:*") as tf:
                members = {}
                for x in tf.getmembers():
                    members[clean_name(x.name)] = x
                for name, link, mode, mtime in hardlinks:
                    tgt = members.get(link)
                    if tgt is None or not tgt.isfile():
                        broken_hardlinks.append(f"{name} -> {link}")
                        continue
                    data = tf.extractfile(tgt).read()
                    tout.addfile(file_info("ubuntu/" + name, len(data), int(mtime), mode), io.BytesIO(data))
                    count["base"] += 1

        # ---- 2. node (strip top dir -> ubuntu/opt/node) ----
        with tarfile.open(args.node, "r|*") as tin:
            for m in tin:
                name = clean_name(m.name)
                if not name or name == ".":
                    continue
                if name == top:
                    tout.addfile(dir_info("ubuntu/opt/node", now))
                    continue
                if not name.startswith(prefix):
                    continue
                rest = name[len(prefix):].rstrip("/")
                if not rest:
                    continue
                m.name = "ubuntu/opt/node/" + rest
                if m.linkname:
                    ln = clean_name(m.linkname)
                    if ln.startswith(prefix):
                        m.linkname = "ubuntu/opt/node/" + ln[len(prefix):]
                sanitize(m)
                if m.isfile():
                    tout.addfile(m, tin.extractfile(m))
                else:
                    tout.addfile(m)
                count["node"] += 1

        # ---- 3. hana-server (node_modules already linux-<arch>) ----
        hs = os.path.abspath(args.server)
        hs_root = "ubuntu/opt/hana-server"
        tout.addfile(dir_info(hs_root, now))
        for dirpath, dirnames, filenames in os.walk(hs):
            dirnames.sort()
            filenames.sort()
            rel_dir = os.path.relpath(dirpath, hs)
            rel_dir = "" if rel_dir == "." else rel_dir.replace("\\", "/")
            for d in list(dirnames):
                rel_d = (rel_dir + "/" + d) if rel_dir else d
                full_d = os.path.join(dirpath, d)
                if os.path.islink(full_d):
                    dirnames.remove(d)
                    tout.addfile(link_info(hs_root + "/" + rel_d, os.readlink(full_d).replace("\\", "/"), now))
                    continue
                mode = (os.stat(full_d).st_mode & 0o777) if posix else 0o755
                tout.addfile(dir_info(hs_root + "/" + rel_d, now, mode))
            for fn in filenames:
                rel = (rel_dir + "/" + fn) if rel_dir else fn
                if rel == ".verified":
                    continue  # written below with sane values
                if (rel_dir == "" and fn in skip_top) or fn.lower() == "hana-server.exe":
                    notes.append(f"skipped: {rel}")
                    continue
                full = os.path.join(dirpath, fn)
                if os.path.islink(full):
                    tout.addfile(link_info(hs_root + "/" + rel, os.readlink(full).replace("\\", "/"), now))
                    continue
                st = os.stat(full)
                mode = ((st.st_mode & 0o777) | 0o400) if posix else 0o644
                with open(full, "rb") as f:
                    tout.addfile(file_info(hs_root + "/" + rel, st.st_size, now, mode), f)
                count["server"] += 1

        # ---- 4. extras ----
        vj = {
            "schema": 1,
            "kind": "server",
            "channel": args.channel,
            "train": args.train,
            "version": args.version,
            "versionDir": "/opt/hana-server",
            "sha256": args.sha256,
            "platformArch": args.platform_arch,
            "activatedAt": activated_at,
        }
        vdata = (json.dumps(vj, indent=2) + "\n").encode()
        tout.addfile(file_info(hs_root + "/.verified", len(vdata), now), io.BytesIO(vdata))

        if not args.no_hana_license:
            lic = args.hana_license or DEFAULT_HANA_LICENSE
            with open(lic, "rb") as f:
                data = f.read()
            tout.addfile(file_info(hs_root + "/LICENSE-HanaAgent", len(data), now), io.BytesIO(data))

        resolv = "".join(f"nameserver {s.strip()}\n" for s in args.dns.split(",") if s.strip()).encode()
        tout.addfile(file_info("ubuntu/etc/resolv.conf", len(resolv), now), io.BytesIO(resolv))

    print("entries:", count, file=sys.stderr)
    for n in notes:
        print("note:", n, file=sys.stderr)
    if broken_hardlinks:
        print("broken hardlinks:", broken_hardlinks, file=sys.stderr)
        raise SystemExit("hardlink targets missing; payload incomplete")
    print("size:", os.path.getsize(args.out), file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description="Build rootfs.payload (see docs/pipeline.md)")
    ap.add_argument("--base", required=True, help="ubuntu-base rootfs tarball (.tar.gz)")
    ap.add_argument("--node", required=True, help="official Node linux tarball (.tar.xz)")
    ap.add_argument("--server", required=True, help="hana-server tree (bundle/, lib/, node_modules/ ...)")
    ap.add_argument("--out", required=True, help="output payload path (gzip tar, top dir ubuntu/)")
    ap.add_argument("--version", required=True, help="Hana server version, e.g. 1.5.118-beta")
    ap.add_argument("--sha256", default="", help="server artifact sha256, written to .verified")
    ap.add_argument("--platform-arch", default="linux-arm64", help=".verified platformArch (default linux-arm64)")
    ap.add_argument("--channel", default="stable")
    ap.add_argument("--train", type=int, default=0)
    ap.add_argument("--activated-at", default="", help="ISO time for .verified (default: build time, UTC)")
    ap.add_argument("--dns", default=DEFAULT_DNS, help="comma separated nameservers for /etc/resolv.conf")
    ap.add_argument("--hana-license", default=None,
                    help="HanaAgent Apache-2.0 license text to bundle at /opt/hana-server/LICENSE-HanaAgent "
                         "(default: licenses/HanaAgent-LICENSE.txt in this repo, if present)")
    ap.add_argument("--no-hana-license", action="store_true", help="do not bundle the license text")
    ap.add_argument("--skip-top", default="node,hana-server.exe,hana-server,hana",
                    help="comma separated top-level file names under --server to skip "
                         "(default: node,hana-server.exe,hana-server,hana; the source-built server tree "
                         "carries its own Node runtime and shell wrappers that the rootfs does not need)")
    args = ap.parse_args()

    validate_inputs(args)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    try:
        build(args)
    except BaseException:
        try:
            if os.path.exists(args.out):
                os.remove(args.out)
        except OSError:
            pass
        raise


if __name__ == "__main__":
    main()
