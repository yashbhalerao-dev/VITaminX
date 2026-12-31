"""Read-only dashboard smoke test. Creates and logs out demo sessions, never edits records."""
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin

import requests


def verify(base, slug):
    with requests.Session() as client:
        client.verify = os.getenv("REQUESTS_CA_BUNDLE") or True
        root = client.get(base, timeout=45)
        root.raise_for_status()
        def post(path):
            return client.post(urljoin(base, path), headers={"X-CSRFToken":client.cookies["csrftoken"], "Referer":base},
                               allow_redirects=False, timeout=45)
        response = post("demo/enter/" + slug + "/")
        staff = slug.startswith("d0") or slug == "supervisor"
        dashboard = "/officer/" if staff else "/my/"
        assert response.status_code == 302 and response.headers.get("Location") == dashboard, (slug, response.status_code)
        page = client.get(urljoin(base, dashboard), timeout=45)
        assert page.status_code == 200 and "Switch account" in page.text and page.url.endswith(dashboard), slug
        if staff:
            path = "api/grievances/?all=1" if slug == "supervisor" else "api/grievances/?mine=1&all=1"
            data = client.get(urljoin(base, path), timeout=45).json()
            assert data["count"] >= (25 if slug == "supervisor" else 1)
            if slug != "supervisor":
                assert all(r["department_id"] == slug.upper() for r in data["results"])
            count = data["count"]
        else:
            data = client.get(urljoin(base, "api/me/grievances/"), timeout=45).json()
            count = len(data["results"])
            assert count >= 5
        out = post("accounts/logout/")
        assert out.status_code == 302 and out.headers["Location"] == "/"
        print(slug, dashboard, count, flush=True)


if __name__ == "__main__":
    base = sys.argv[1].rstrip("/") + "/"
    html = requests.get(base, timeout=45).text
    slugs = re.findall(r'action="/demo/enter/([a-z0-9]+)/"', html)
    assert len(set(slugs)) == len(slugs) == 26
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda slug: verify(base, slug), slugs))
    print("All 26 dashboards and logouts passed")
