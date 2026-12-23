"""Render aggregate default-branch commit counts by author hour (KST)."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

OWNER = os.environ.get("PROFILE_OWNER", "ashadeveloperr")
KST = timezone(timedelta(hours=9))
NOW = datetime.now(timezone.utc)
SINCE = (NOW - timedelta(days=180)).isoformat(timespec="seconds")
PUBLIC_TOKEN = os.environ.get("GH_TOKEN", "")
PRIVATE_TOKEN = os.environ.get("PROFILE_ACTIVITY_READ_TOKEN", "")
BASE = "https://api.github.com"

class GitHubOnlyRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != "https" or target.netloc != "api.github.com":
            raise RuntimeError("Unexpected API redirect origin")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

OPENER = build_opener(GitHubOnlyRedirect())

def pages(path, parameters, token="", public_only=False):
    url = BASE + path + "?" + urlencode(parameters)
    while url:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc != "api.github.com":
            raise RuntimeError("Unexpected API origin")
        headers = {"Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28",
                   "User-Agent": "profile-commit-hours"}
        if token:
            headers["Authorization"] = "Bearer " + token
        try:
            response = OPENER.open(Request(url, headers=headers), timeout=30)
        except HTTPError as error:
            if error.code == 409:  # Empty repository.
                return
            if error.code == 403 and token and public_only:
                headers.pop("Authorization", None)
                response = OPENER.open(Request(url, headers=headers), timeout=30)
            else:
                raise
        with response:
            data = json.load(response)
            if not isinstance(data, list):
                raise RuntimeError("Expected a paginated list")
            yield from data
            url = next((link.split(";")[0].strip()[1:-1]
                        for link in response.headers.get("Link", "").split(",")
                        if 'rel="next"' in link), None)

def collect():
    counts = [0] * 24
    seen = set()
    public_repos = [(repo, PUBLIC_TOKEN, True)
                    for repo in pages(f"/users/{OWNER}/repos", {"type":"owner", "per_page":100},
                                      PUBLIC_TOKEN, True)
                    if not repo["private"]]
    private_repos = []
    if PRIVATE_TOKEN:
        private_repos = [(repo, PRIVATE_TOKEN, False)
                         for repo in pages("/user/repos", {
                             "visibility":"private", "affiliation":"owner", "per_page":100
                         }, PRIVATE_TOKEN)
                         if repo["private"] and repo["owner"]["login"].lower() == OWNER.lower()]
        if not private_repos:
            raise RuntimeError("No private repositories accessible with configured token")
    for repo, token, public_only in public_repos + private_repos:
        if repo["name"].lower() == OWNER.lower():
            continue
        for entry in pages(f'/repos/{repo["full_name"]}/commits',
                           {"author":OWNER, "since":SINCE, "per_page":100},
                           token, public_only):
            sha = entry["sha"]
            if sha in seen:
                continue
            seen.add(sha)
            stamp = datetime.fromisoformat(entry["commit"]["author"]["date"].replace("Z", "+00:00"))
            if NOW - timedelta(days=180) <= stamp <= NOW:
                counts[stamp.astimezone(KST).hour] += 1
    # No repository-level data, commit metadata or credentials are returned.
    return counts, bool(private_repos)

def render(counts, includes_private=False):
    label = "Commits by hour" if includes_private else "Public commits by hour"
    scope = "Public + selected private repositories" if includes_private else "Public repositories only"
    width, height = 900, 320
    left, right, top, bottom = 65, 875, 70, 250
    peak = max(max(counts), 1)
    # Choose legible integer ticks and a consistent chart width.
    rough = max(1, (peak + 3) // 4)
    power = 10 ** (len(str(rough)) - 1)
    step = next((power * n for n in (1, 2, 5, 10) if power * n >= rough))
    upper = step * ((peak + step - 1) // step)
    slot = (right - left) / 24
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">',
           f'<title>{label} (KST, last 180 days)</title>',
           '<rect width="900" height="320" rx="12" fill="#161b22" stroke="#30363d"/>',
           '<g font-family="Arial, Helvetica, sans-serif">',
           f'<text x="24" y="31" fill="#e6edf3" font-size="19" font-weight="bold">{label}</text>',
           f'<text x="24" y="51" fill="#8b949e" font-size="12">Last 180 days · KST · {sum(counts):,} commits · {scope}</text>']
    for tick in range(0, upper + 1, step):
        y = bottom - (bottom - top) * tick / upper
        svg.append(f'<line x1="{left}" y1="{y:.2f}" x2="{right}" y2="{y:.2f}" stroke="#30363d" stroke-dasharray="3 4"/>')
        svg.append(f'<text x="{left-10}" y="{y+4:.2f}" text-anchor="end" fill="#8b949e" font-size="11">{tick}</text>')
    for hour, count in enumerate(counts):
        x = left + slot * hour
        h = (bottom-top)*count/upper
        color = "#58a6ff" if count == peak else "#388bfd"
        if count:
            svg.append(f'<rect x="{x+4:.2f}" y="{bottom-h:.2f}" width="{slot-8:.2f}" height="{h:.2f}" rx="2" fill="{color}"><title>{hour:02d}:00 KST: {count} commits</title></rect>')
        svg.append(f'<text x="{x+slot/2:.2f}" y="{bottom+19}" text-anchor="middle" fill="#8b949e" font-size="11">{hour:02d}</text>')
    svg.extend(['<text x="470" y="295" text-anchor="middle" fill="#8b949e" font-size="12">Hour of day (KST)</text>',
                '</g></svg>'])
    return "\n".join(svg) + "\n"

if __name__ == "__main__":
    try:
        counts, includes_private = collect()
        Path("activity-hours.svg").write_text(render(counts, includes_private), encoding="utf-8")
    except Exception:
        # Public workflow logs must not expose private repository names, API
        # response bodies, commit metadata, request URLs, or credentials.
        raise SystemExit("Commit-hour aggregation failed. Check configured read access.") from None
