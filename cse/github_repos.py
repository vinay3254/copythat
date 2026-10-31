"""Fetch repository snapshots through an authenticated MCP server, then search locally."""
from __future__ import annotations

import asyncio
import base64
import copy
import hashlib
import json
import os
import re
import tempfile
import threading
import time
from collections import Counter
from contextlib import AsyncExitStack
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlsplit

from cse.search import BM25Index
from cse.types import Record
from cse.uploads import chunk_text

MAX_FILES = 300
MAX_FILE_BYTES = 200_000
MAX_BYTES = 8_000_000
SKIP_DIRS = {'.git', '.venv', 'venv', 'node_modules', '.next', 'dist', 'build', '__pycache__', 'traces', 'reports', 'web'}
EXTENSIONS = {'.py','.js','.ts','.tsx','.jsx','.md','.txt','.json','.yaml','.yml','.toml','.ini','.cfg','.html','.css','.scss','.sql','.sh','.go','.rs','.java','.rb','.php','.c','.cpp','.h','.vue','.svelte','.xml','.rst'}


def describe_repository(owner, repo, snapshot):
    """Routing sees only this text, so name what the repository holds: top folders and file types."""
    paths = [f.get('path', '') for f in snapshot.get('content', []) if isinstance(f, dict)]
    folders = list(dict.fromkeys(p.split('/', 1)[0] for p in paths if '/' in p))
    kinds = Counter(Path(p).suffix.lower() for p in paths if Path(p).suffix)
    text = f"Source code and documentation in GitHub repository {owner}/{repo}"
    if folders:
        text += ". Folders and projects: " + ", ".join(folders[:12])
    if kinds:
        text += ". Files: " + ", ".join(k for k, _ in kinds.most_common(6))
    return text[:600]


def parse_repository(value):
    value = value.strip().rstrip('/')
    if value.startswith(('https://', 'http://')):
        url = urlsplit(value)
        if url.scheme != 'https' or url.hostname != 'github.com' or url.username or url.password or url.query or url.fragment:
            raise ValueError('Use a github.com repository URL or owner/repository')
        value = url.path.strip('/')
    if value.endswith('.git'): value = value[:-4]
    parts = value.split('/')
    if len(parts) != 2 or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}', parts[0]) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', parts[1]) or parts[1] in ('.','..'):
        raise ValueError('Enter a repository as owner/repository or https://github.com/owner/repository')
    return tuple(parts)


def unpack(value):
    if isinstance(value, str):
        try: return json.loads(value)
        except ValueError: return value
    return value


def entries(value):
    value = unpack(value)
    if isinstance(value, list): return value
    if isinstance(value, dict):
        if 'sha' in value or 'path' in value: return [value]
        for key in ('files','items','entries','result','content','commits'):
            if key in value:
                result = entries(value[key])
                if result: return result
    return []


class RepositoryImports:
    def __init__(self, registry):
        self.registry = registry
        self.root = registry.path.parent / 'mcp_repo_cache'
        self.lock = threading.RLock()
        self.jobs = {}
        self.indices = {}

    def _path(self, name):
        return self.root / (hashlib.sha256(name.encode()).hexdigest()[:24] + '.json')

    def snapshot(self, name):
        with self.lock:
            if name not in self.indices:
                path = self._path(name)
                if not path.exists(): return None
                self._index(name, json.loads(path.read_text()))
            return self.indices[name][0]

    def _index(self, name, snapshot):
        records = []
        for file in snapshot['content']:
            path = file['path']
            for number, text in enumerate(chunk_text(file['text'], 3000)):
                raw = f"{snapshot['owner']}/{snapshot['repo']}@{snapshot['commit']}:{path}:{number}"
                rid = f"GH-{name}-{hashlib.sha256(raw.encode()).hexdigest()[:20]}"
                url = f"https://github.com/{snapshot['owner']}/{snapshot['repo']}/blob/{snapshot['commit']}/{quote(path, safe='/')}"
                records.append(Record(id=rid, source=name, kind='mcp', topic=f'repository:{path}', text=f'{path}\n{text}\nSource: {url}'))
        self.indices[name] = (snapshot, BM25Index(records))

    def status(self, name):
        with self.lock:
            job = self.jobs.get(name)
            if job: return copy.deepcopy(job)
            snapshot = self.snapshot(name)
            return self._public(snapshot) if snapshot else None

    @staticmethod
    def _public(snapshot):
        return {key: snapshot[key] for key in ('owner','repo','commit','files','skipped','partial','fetched_at')} | {'state':'ready'}

    def search(self, name, query, k):
        with self.lock:
            if not self.snapshot(name): raise ValueError('Fetch the repository before searching it')
            return self.indices[name][1].search(query, k)

    def remove(self, name):
        with self.lock:
            self.jobs.pop(name, None)
            self.indices.pop(name, None)
            self._path(name).unlink(missing_ok=True)

    def start(self, name, repository):
        owner, repo = parse_repository(repository)
        with self.registry.lock:
            cfg = copy.deepcopy(self.registry.entries[name])
            bound = getattr(self.registry.adapters.get(name), 'server', None)
        if not (name.lower().startswith('github') or 'github' in cfg.get('url','').lower() or 'github' in ' '.join(cfg.get('args',[])).lower()):
            raise ValueError('Choose a connected GitHub MCP source')
        with self.lock:
            if self.jobs.get(name,{}).get('state') == 'fetching':
                raise ValueError('This source is already fetching a repository')
            self.jobs[name] = {'state':'fetching','owner':owner,'repo':repo,'files':0,'skipped':0,'current':'Connecting to GitHub MCP'}
        threading.Thread(target=self._run, args=(name,owner,repo,cfg,bound),daemon=True).start()
        return self.status(name)

    def _run(self, name, owner, repo, cfg, bound):
        temp = None
        try:
            snapshot = asyncio.run(self._fetch(name, owner, repo, cfg, bound))
            self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
            self.root.chmod(0o700)
            with tempfile.NamedTemporaryFile(mode='w',dir=self.root,delete=False) as file:
                json.dump(snapshot,file)
                temp = Path(file.name)
            with self.registry.lock:
                if self.registry.entries.get(name) != cfg:
                    raise ValueError('Source configuration changed during fetch. Fetch again with the current connection.')
                with self.lock:
                    if self.jobs.get(name,{}).get('state') != 'fetching':
                        temp.unlink(missing_ok=True)
                        return
                    temp.replace(self._path(name))
                    self._index(name,snapshot)
                cfg.update(adapter='github_repository', search_tool='get_file_contents', query_arg=None, enabled=True,
                           description=describe_repository(owner, repo, snapshot),
                           note='Repository source files fetched through MCP; searches use the indexed commit snapshot.',
                           extra_args={'owner':owner,'repo':repo}, repository={'owner':owner,'repo':repo})
                self.registry.add(cfg)
                with self.lock: self.jobs[name] = self._public(snapshot)
        except Exception as exc:
            if temp is not None: temp.unlink(missing_ok=True)
            with self.lock:
                if name in self.jobs:
                    self.jobs[name].update(state='error',error=str(exc) if isinstance(exc,ValueError) else 'Repository fetch failed. Check repository access and MCP connection.')

    async def _fetch(self, name, owner, repo, cfg, bound):
        from cse.mcp_sources import Client, StdioServerParameters, _http, base_env, substitute, safe_tool
        async with AsyncExitStack() as stack:
            config = substitute(cfg)
            if bound is not None:
                transport = bound
            elif config['transport'] == 'http':
                transport = _http(config['url'],config.get('headers',{}))
            else:
                from mcp.client.stdio import stdio_client
                stderr = stack.enter_context(open(os.devnull,'w'))
                transport = stdio_client(StdioServerParameters(command=config['command'],args=config.get('args',[]),env={**base_env(),**config.get('env',{})}),errlog=stderr)
            client = await stack.enter_async_context(Client(transport,read_timeout_seconds=20))
            tools = {tool.name:tool for tool in (await client.list_tools()).tools if safe_tool(tool)}
            if not {'get_file_contents','list_commits'} <= tools.keys():
                raise ValueError('GitHub MCP must expose read-only get_file_contents and list_commits tools')
            async def call(tool, arguments):
                with self.lock:
                    if self.jobs.get(name,{}).get('state') != 'fetching':
                        raise ValueError('Repository fetch cancelled')
                async with asyncio.timeout(25):
                    result = await client.call_tool(tool, arguments)
                if result.is_error: raise ValueError('GitHub MCP could not read repository contents. Check repository name and token permissions.')
                # GitHub returns full text as an embedded resource alongside metadata.
                if tool == 'get_file_contents':
                    for block in result.content:
                        resource = getattr(block,'resource',None)
                        text = getattr(resource,'text',None)
                        if text is not None: return {'content':text,'encoding':'utf-8'}
                if result.structured_content is not None: return result.structured_content
                values = [unpack(block.text) for block in result.content if hasattr(block,'text')]
                if len(values) == 1: return values[0]
                structured = [item for value in values for item in (value if isinstance(value,list) else [value]) if isinstance(item,dict)]
                return structured or '\n'.join(str(value) for value in values)
            commits = entries(await call('list_commits',{'owner':owner,'repo':repo,'perPage':1}))
            if not commits or not re.fullmatch(r'[a-fA-F0-9]{40}',str(commits[0].get('sha',''))):
                raise ValueError('Could not resolve repository commit; repository may be empty or inaccessible')
            commit = commits[0]['sha']
            queue = ['']; files=[]; skipped=0; partial=False; directories=set()
            async with asyncio.timeout(600):
                while queue:
                    directory=queue.pop(0)
                    if directory in directories: continue
                    directories.add(directory)
                    if len(directories)>150:
                        partial=True; break
                    with self.lock: self.jobs[name]['current'] = directory or 'Repository root'
                    listing=entries(await call('get_file_contents',{'owner':owner,'repo':repo,'path':directory,'ref':commit}))
                    for item in listing:
                        path=item.get('path','')
                        parts=PurePosixPath(path).parts
                        valid=bool(path) and not path.startswith('/') and '..' not in parts and len(parts)<=10
                        if not valid or any(part in SKIP_DIRS for part in parts) or (PurePosixPath(path).name.startswith('.env') and not path.endswith('.example')):
                            skipped+=1; continue
                        if item.get('type')=='dir': queue.append(path); continue
                        if item.get('type')!='file' or (PurePosixPath(path).suffix.lower() not in EXTENSIONS and PurePosixPath(path).name not in ('LICENSE','Dockerfile','Makefile','.gitignore')) or path.endswith(('package-lock.json','yarn.lock','pnpm-lock.yaml')) or item.get('size',0)>MAX_FILE_BYTES:
                            skipped+=1; continue
                        if len(files)>=MAX_FILES: partial=True; break
                        files.append(path)
                    if partial: break
                output=[]; total=0; semaphore=asyncio.Semaphore(6)
                async def read(path):
                    async with semaphore:
                        with self.lock: self.jobs[name]['current']=path
                        try:
                            data=unpack(await call('get_file_contents',{'owner':owner,'repo':repo,'path':path,'ref':commit}))
                            text=data.get('content','') if isinstance(data,dict) else str(data)
                            if isinstance(data,dict) and data.get('encoding')=='base64':
                                text=base64.b64decode(text).decode('utf-8')
                            if not isinstance(text,str) or not text.strip() or '\x00' in text: return None
                            if len(text.encode())>MAX_FILE_BYTES: return None
                            with self.lock: self.jobs[name]['files']+=1
                            return {'path':path,'text':text}
                        except Exception: return None
                for file in await asyncio.gather(*(read(path) for path in files)):
                    if file is None: skipped+=1; partial=True; continue
                    size=len(file['text'].encode())
                    if total+size>MAX_BYTES: skipped+=1; partial=True; continue
                    total+=size; output.append(file)
                if not output: raise ValueError('Repository contains no supported readable source files')
                return {'owner':owner,'repo':repo,'commit':commit,'content':output,'files':len(output),'skipped':skipped,'partial':partial,'fetched_at':time.time()}
