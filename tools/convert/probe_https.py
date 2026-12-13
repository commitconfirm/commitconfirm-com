#!/usr/bin/env python3
"""Ask whether each external http:// link also answers over https.

    python3 tools/convert/probe_https.py OUT/conversion-report.json [RESULTS.json]

Reads the http:// links convert.py listed, requests the https:// form of each
(HEAD, then GET if HEAD is refused) and prints one line per link. A link is
upgradable when the https request, after any redirects, ends in status 200
without leaving https. The upgradable ones go into `https_upgrades` in
rules.py by hand, so the conversion itself stays offline and repeatable.

Only the public link URLs are requested, with a generic User-Agent and no
other headers. Nothing from the export is sent.
"""
import json
import ssl
import sys
import urllib.error
import urllib.request

AGENT = {"User-Agent": "Mozilla/5.0"}


def probe(url):
    """(status or error text, final URL) for the https form of an http URL."""
    target = "https://" + url[len("http://"):]
    last = ("no answer", target)
    for method in ("HEAD", "GET"):
        request = urllib.request.Request(target, headers=AGENT, method=method)
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                return response.status, response.geturl()
        except urllib.error.HTTPError as error:
            last = (error.code, error.geturl())
        except (urllib.error.URLError, ssl.SSLError, OSError) as error:
            last = (str(getattr(error, "reason", error))[:80], target)
    return last


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not 1 <= len(argv) <= 2:
        print(__doc__, file=sys.stderr)
        return 2
    with open(argv[0], encoding="utf-8") as handle:
        links = sorted({entry["url"] for entry in json.load(handle)["external_http_links"]})
    results = []
    for url in links:
        status, final = probe(url)
        upgrade = status == 200 and final.startswith("https://")
        results.append({"url": url, "https_status": status, "final_url": final, "upgrade": upgrade})
        print("%-8s %-5s %s%s" % ("UPGRADE" if upgrade else "keep", status, url,
                                  "" if final == "https://" + url[7:] else "  -> " + final))
    if len(argv) == 2:
        with open(argv[1], "w", encoding="utf-8") as handle:
            json.dump(results, handle, indent=2)
    print("%d of %d links answer 200 over https" % (sum(r["upgrade"] for r in results), len(results)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
