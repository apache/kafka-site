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
import logging
import pathlib
import re
import urllib.request

BASE = "https://cwiki.apache.org/confluence"
ROOT_PAGE_ID = "50859233"
OUT_DIR = pathlib.Path("content/en/kip")
KIP_RE = re.compile(r"^\s*KIP[\s\-_:]+(\d+)\b", re.IGNORECASE)
TINY_RE = re.compile(r"^/x/[A-Za-z0-9_-]+$")


# Typical Confluence REST API response from /rest/api/content/{id}/child/page:
# {
#   "results": [
#     {
#       "id": "123898922",
#       "title": "KIP-500: Replace ZooKeeper with a Self-Managed Metadata Quorum",
#       "_links": {"tinyui": "/x/KoxiBw", "webui": "/spaces/KAFKA/pages/123898922/..."}
#     }
#   ],
#   "_links": {"next": "/rest/api/content/50859233/child/page?limit=200&start=200"}
# }
def fetch_children():
    pages = []
    url = f"{BASE}/rest/api/content/{ROOT_PAGE_ID}/child/page?limit=200"
    while url:
        with urllib.request.urlopen(url, timeout=30) as resp:
            data = json.loads(resp.read())
        pages.extend(data.get("results", []))
        next_path = data.get("_links", {}).get("next") or ""
        url = f"{BASE}{next_path}" if next_path.startswith("/rest/api/") else None
    return pages


def main():
    logging.basicConfig(format="%(levelname)s: %(message)s", level=logging.INFO)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Sort by page ID so the oldest page wins deterministically if a KIP number is duplicated.
    by_kip = {}
    for page in sorted(fetch_children(), key=lambda p: int(p["id"])):
        m = KIP_RE.match(page.get("title", ""))
        tiny = page.get("_links", {}).get("tinyui", "")
        if not m or not TINY_RE.match(tiny):
            continue
        num = int(m.group(1))
        if num <= 0:
            continue
        if num in by_kip:
            logging.warning(
                "Duplicate KIP-%d ignored: page %s (%r); keeping %s",
                num, page["id"], page.get("title", ""), by_kip[num],
            )
            continue
        by_kip[num] = f"{BASE}{tiny}"

    added = 0
    for num, url in sorted(by_kip.items()):
        path = OUT_DIR / f"{num}.md"
        if path.exists():
            continue
        path.write_text(
            "---\n"
            'title: "Kafka Improvement Proposals (KIPs)"\n'
            f'redirect_to: "{url}"\n'
            "---\n\n"
            f"Redirecting to [KIP-{num}]({url}) on the Apache Kafka Confluence wiki…\n",
            encoding="utf-8",
        )
        added += 1

    logging.info("Added %d KIP redirect(s).", added)


if __name__ == "__main__":
    main()
