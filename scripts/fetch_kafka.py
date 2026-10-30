"""Fetch only approved Apache Kafka sources. Downloaded content is inert input.

Restart to resume: complete files are skipped; interrupted files are re-requested.
The 600 MB ceiling includes existing files and bytes received in failed attempts.
"""
from __future__ import annotations
import argparse
from datetime import date
import json
from pathlib import Path
import re
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path('data/raw/kafka')
LIMIT = 600_000_000 - 1
FIELDS = 'summary,description,status,resolution,priority,issuetype,components,fixVersions,versions,created,updated,resolutiondate,reporter,assignee,comment'

class DownloadLimit(RuntimeError):
    pass

class ApprovedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not approved(newurl):
            raise urllib.error.URLError('redirect outside approved sources')
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def approved(url):
    p = urllib.parse.urlsplit(url)
    return p.scheme == 'https' and ((p.netloc == 'issues.apache.org' and p.path == '/jira/rest/api/2/search') or
        (p.netloc == 'lists.apache.org' and p.path == '/api/mbox.lua') or
        (p.netloc == 'kafka.apache.org') or
        (p.netloc == 'cwiki.apache.org' and p.path.startswith('/confluence/')))

class Fetcher:
    def __init__(self, root=ROOT, limit=LIMIT):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.limit = limit
        self.used = sum(p.stat().st_size for p in self.root.rglob('*') if p.is_file())
        self.last = 0
        self.entries = []
        self.opener = urllib.request.build_opener(ApprovedRedirect())

    def get(self, url, name):
        if not approved(url):
            raise ValueError('unapproved source')
        path = self.root / name
        if path.exists():
            self.entries.append(dict(url=url, file=name, status='cached', bytes=path.stat().st_size))
            return path
        path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(3):
            time.sleep(max(0, .5 - (time.monotonic() - self.last)))
            self.last = time.monotonic()
            try:
                req = urllib.request.Request(url, headers={'User-Agent': 'ContextSelectionEngine/1.0 (Apache Kafka public research)'})
                with self.opener.open(req, timeout=30) as response:
                    size = int(response.headers.get('Content-Length', 0))
                    if self.used + size >= self.limit:
                        raise DownloadLimit('raw download would exceed 600 MB')
                    with path.with_suffix(path.suffix + '.part').open('wb') as out:
                        while chunk := response.read(65536):
                            self.used += len(chunk)
                            if self.used >= self.limit:
                                raise DownloadLimit('raw download reached 600 MB ceiling')
                            out.write(chunk)
                path.with_suffix(path.suffix + '.part').replace(path)
                self.entries.append(dict(url=url, file=name, status='ok', bytes=path.stat().st_size))
                print(name, path.stat().st_size, flush=True)
                return path
            except DownloadLimit:
                raise
            except (OSError, urllib.error.URLError) as exc:
                print(name, str(exc), flush=True)
                if isinstance(exc, urllib.error.HTTPError) and exc.code == 404:
                    self.entries.append(dict(url=url, file=name, status='failed', error=str(exc)))
                    return None
                if attempt < 2:
                    retry = exc.headers.get('Retry-After', '') if isinstance(exc, urllib.error.HTTPError) else ''
                    time.sleep(min(60, int(retry)) if retry.isdigit() else 2 ** (attempt + 1))
                else:
                    self.entries.append(dict(url=url, file=name, status='failed', error=str(exc)))
        return None

    def save(self):
        (self.root / 'manifest.json').write_text(json.dumps(dict(fetched=date.today().isoformat(), raw_bytes=self.used, sources=self.entries), indent=2))

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', type=Path, default=ROOT)
    args = ap.parse_args()
    f = Fetcher(args.root)
    try:
        # Versioned docs first so a blocked archive cannot prevent a useful demo.
        for ver in ('22','28','33','37','39','44'):
            
            for section in ('broker-configs', 'producer-configs', 'consumer-configs'):
                f.get(f'https://kafka.apache.org/{ver}/configuration/{section}/', f'docs/{ver}-{section}.html')
            f.get(f'https://kafka.apache.org/{ver}/getting-started/upgrade/', f'docs/{ver}-upgrade.html')
        index = f.get('https://cwiki.apache.org/confluence/display/KAFKA/Kafka+Improvement+Proposals', 'kips/index.html')
        if index:
            links = re.findall(r'href=[\"\']([^\"\']+)', index.read_text(errors='replace'))
            urls = sorted({urllib.parse.urljoin('https://cwiki.apache.org', x.replace('&amp;', '&')) for x in links if re.search(r'KIP[-+ %]*(?:\d|%3A)', x, re.I)})
            for url in urls[:80]:
                if approved(url):
                    import hashlib
                    f.get(url, 'kips/' + hashlib.sha256(url.encode()).hexdigest()[:16] + '.html')
        for start in range(0, 25000, 100):
            params = urllib.parse.urlencode(dict(jql='project=KAFKA AND created >= "2019-01-01" ORDER BY created ASC', fields=FIELDS, maxResults=100, startAt=start))
            path = f.get('https://issues.apache.org/jira/rest/api/2/search?' + params, f'jira/{start:05}.json')
            if not path:
                break
            page = json.loads(path.read_text())
            if start + len(page.get('issues', [])) >= page.get('total', 0) or not page.get('issues'):
                break
        today = date.today()
        for year in range(today.year - 2, today.year + 1):  # last ~24 months keeps the total under the 600 MB cap
            for month in range(1,13):
                if (year, month) < (today.year - 2, today.month) or (year, month) >= (today.year, today.month):
                    if (year, month) < (today.year - 2, today.month):
                        continue
                    break
                name = f'{year}-{month:02}'
                if not f.get(f'https://lists.apache.org/api/mbox.lua?list=dev@kafka.apache.org&date={name}', f'mail/{name}.mbox'):
                    # A consistently blocked host should not get 90 more retries.
                    return
    finally:
        f.save()

if __name__ == '__main__':
    main()
