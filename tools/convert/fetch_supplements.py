#!/usr/bin/env python3
"""Download the three public files the conversion needs that are not in the export.

    python3 tools/convert/fetch_supplements.py DIR

Writes DIR/gists/<id>/<file> for each gist that a post embedded and
DIR/hotlinked/<file> for the one image a post hotlinked from another site.
Only public URLs are requested and nothing from the export is sent anywhere.
convert.py itself never uses the network.
"""
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rules import DEFAULT  # noqa: E402

AGENT = {"User-Agent": "site-conversion-script"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as response:
        return response.read()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    out = os.path.expanduser(argv[0])
    for gist_id, spec in DEFAULT.gists.items():
        meta = json.loads(get("https://api.github.com/gists/" + gist_id))
        if meta["owner"]["login"] != spec["owner"] or spec["file"] not in meta["files"]:
            print("gist %s is not %s/%s any more" % (gist_id, spec["owner"], spec["file"]), file=sys.stderr)
            return 1
        data = get(meta["files"][spec["file"]]["raw_url"])
        path = os.path.join(out, "gists", gist_id, spec["file"])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data)
        print("%7d bytes  %s" % (len(data), path))
    for url, rel in DEFAULT.hotlinked.items():
        data = get(url)
        path = os.path.join(out, "hotlinked", os.path.basename(rel))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data)
        print("%7d bytes  %s" % (len(data), path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
