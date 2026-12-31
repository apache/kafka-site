#!/usr/bin/env python3
# Licensed to the Apache Software Foundation (ASF) under one or more
# contributor license agreements.  See the NOTICE file distributed with
# this work for additional information regarding copyright ownership.
# The ASF licenses this file to You under the Apache License, Version 2.0
# (the "License"); you may not use this file except in compliance with
# the License.  You may obtain a copy of the License at
#
#    http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Generate Hugo redirect pages in content/en/kip/ from Confluence's KIP page tree."""

import json
import pathlib
import re
import sys
import urllib.request

BASE = "https://cwiki.apache.org/confluence"
ROOT_PAGE_ID = "50859233"
KIP_RE = re.compile(r"^\s*KIP[\s\-_:]+(\d+)\b", re.IGNORECASE)
TINY_RE = re.compile(r"^/x/[A-Za-z0-9_-]+$")


def fetch_children():
    pages = []
    url = f"{BASE}/rest/api/content/{ROOT_PAGE_ID}/child/page?limit=200"
    while url:
        with urllib.request.urlopen(url, timeout=30) as resp:
            data = json.loads(resp.read())
        pages.extend(data.get("results", []))
        nxt = data.get("_links", {}).get("next")
        url = f"{BASE}{nxt}" if nxt else None
    return pages


def main():
    out_dir = (
        pathlib.Path(sys.argv[1])
        if len(sys.argv) > 1
        else pathlib.Path(__file__).resolve().parent.parent / "content" / "en" / "kip"
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    # Sort by page ID so the oldest page wins deterministically if a KIP number is duplicated.
    by_kip = {}
    for page in sorted(fetch_children(), key=lambda p: int(p["id"])):
        m = KIP_RE.match(page.get("title", ""))
        tiny = page.get("_links", {}).get("tinyui", "")
        if not m or not TINY_RE.match(tiny):
            continue
        num = int(m.group(1))
        if num > 0 and num not in by_kip:
            by_kip[num] = f"{BASE}{tiny}"

    added = []
    for num, url in sorted(by_kip.items()):
        path = out_dir / f"{num}.md"
        if path.exists():
            continue
        path.write_text(f'---\ntitle: "KIP-{num}"\nredirect_to: "{url}"\n---\n', encoding="utf-8")
        added.append(num)

    print(f"Added {len(added)} KIP redirect(s).")


if __name__ == "__main__":
    main()
