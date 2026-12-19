#!/usr/bin/env python3
"""Sanitize an existing rootfs.payload: drop privacy-sensitive entries and rewrite .verified.

Stream-copies members so tar headers stay untouched (unpacking on Windows drops +x
and flattens modes). The default drop list is the hana-go privacy list: agent data,
logs, temp caches, probe scripts left in a rootfs during testing.

Drop patterns: a path matches the entry itself and its subtree (`name == p` or
`name.startswith(p + "/")`); a trailing `*` makes it a plain prefix match (for
log files like `cli-chat*`).

  python3 scripts/sanitize_payload.py in.payload out.payload --platform-arch linux-arm64
"""
import argparse
import io
import json
import os
import sys
import tarfile

DEFAULT_DROP = (
    "ubuntu/tmp/cli-chat*",
    "ubuntu/tmp/hana.log",
    "ubuntu/root/.hanako",
    "ubuntu/root/OH-WorkSpace",
    "ubuntu/root/probe*",
    "ubuntu/root/start-hana.sh",
    "ubuntu/tmp/node-compile-cache",
)

VERIFIED = "ubuntu/opt/hana-server/.verified"


def matches(name, patterns):
    for p in patterns:
        if p.endswith("*"):
            if name.startswith(p[:-1]):
                return True
        elif name == p or name.startswith(p + "/"):
            return True
    return False


def sanitize(args):
    drops = tuple(args.drop) if args.drop else DEFAULT_DROP
    dropped = []
    kept = 0
    seen_verified = False

    with tarfile.open(args.src, "r|*") as tin, tarfile.open(args.dst, "w|gz") as tout:
        for m in tin:
            name = m.name
            while name.startswith("./"):
                name = name[2:]
            if matches(name, drops):
                dropped.append(name)
                continue
            if name == VERIFIED and not args.keep_verified:
                seen_verified = True
                raw = tin.extractfile(m).read().decode("utf-8")
                j = json.loads(raw)
                j["versionDir"] = "/opt/hana-server"
                if args.platform_arch:
                    j["platformArch"] = args.platform_arch
                payload = (json.dumps(j, indent=2) + "\n").encode("utf-8")
                m.size = len(payload)
                tout.addfile(m, io.BytesIO(payload))
                kept += 1
                continue
            if m.isfile():
                tout.addfile(m, tin.extractfile(m))
            else:
                tout.addfile(m)
            kept += 1

    if not args.keep_verified and not seen_verified:
        print(f"warning: {VERIFIED} not found in payload", file=sys.stderr)
    print(f"kept={kept} dropped={len(dropped)}", file=sys.stderr)
    for d in dropped[:40]:
        print("  drop", d, file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description="Sanitize a rootfs.payload (see docs/pipeline.md)")
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--drop", action="append", default=None,
                    help="path or subtree to drop, trailing * for prefix (repeatable); "
                         "defaults to the hana-go privacy list")
    ap.add_argument("--platform-arch", default=None,
                    help="rewrite .verified platformArch (e.g. linux-arm64)")
    ap.add_argument("--keep-verified", action="store_true", help="keep .verified untouched")
    args = ap.parse_args()

    if os.path.abspath(args.src) == os.path.abspath(args.dst):
        raise SystemExit("src and dst must differ")
    if not os.path.isfile(args.src):
        raise SystemExit(f"src not found: {args.src}")

    os.makedirs(os.path.dirname(os.path.abspath(args.dst)), exist_ok=True)
    try:
        sanitize(args)
    except BaseException:
        try:
            if os.path.exists(args.dst):
                os.remove(args.dst)
        except OSError:
            pass
        raise


if __name__ == "__main__":
    main()
