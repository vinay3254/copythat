import time
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from cse.github_repos import parse_repository
from cse.mcp_sources import McpSourceRegistry


def wait_ready(reg):
    end = time.monotonic() + 5
    while time.monotonic() < end:
        state = reg.repositories.status('github')
        if state.get('state') in ('ready', 'error'):
            return state
        time.sleep(.01)
    raise AssertionError('Import did not finish')


def test_repo_input_accepts_urls_and_rejects_unsafe_paths():
    assert parse_repository('https://github.com/team/project.git') == ('team', 'project')
    assert parse_repository('team/project') == ('team', 'project')
    for value in ['https://elsewhere.test/team/project', '../project', 'team/../file', 'https://user:pass@github.com/team/project']:
        with pytest.raises(ValueError): parse_repository(value)


def test_repo_fetch_uses_mcp_and_indexes_code_beyond_readme(tmp_path):
    server = MCPServer('repository')
    calls = []
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def list_commits(owner: str, repo: str, perPage: int = 1):
        return [{'sha': 'a' * 40}]
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def get_file_contents(owner: str, repo: str, path: str, ref: str = ''):
        calls.append((path, ref))
        if path == '':
            return [{'path': 'README.md', 'type': 'file', 'size': 30}, {'path': 'src', 'type': 'dir'}, {'path': '.env', 'type': 'file'}, {'path': '../outside.py', 'type': 'file'}]
        if path == 'src': return [{'path': 'src/engine.py', 'type': 'file', 'size': 80}]
        return {'content': 'Retrieval budget uses six calls.' if path.endswith('.py') else 'Project introduction.', 'encoding': 'utf-8'}
    reg = McpSourceRegistry(tmp_path / 'sources.json')
    reg.add({'name':'github','description':'Project','transport':'stdio','command':'python','args':[], 'search_tool':'get_file_contents'})
    reg.bind_server('github', server)
    reg.repositories.start('github', 'team/project')
    result = wait_ready(reg)
    assert result['state'] == 'ready', result.get('error',result)
    assert result['files'] == 2
    assert all(ref == 'a'*40 for _, ref in calls)
    assert '.env' not in [path for path, _ in calls]
    assert '../outside.py' not in [path for path, _ in calls]
    records = reg.search('github','retrieval budget',2)
    assert records and 'src/engine.py' in records[0].text
    assert 'https://github.com/team/project/blob/' in records[0].text
    reg.close()
    reloaded = McpSourceRegistry(tmp_path / 'sources.json')
    assert reloaded.search('github','retrieval budget',1)
    reloaded.close()


def test_repository_description_names_folders_and_file_types():
    from cse.github_repos import describe_repository
    snapshot = {'content': [{'path': 'PlacementMNIT/app.js'}, {'path': 'PlacementMNIT/README.md'},
                            {'path': 'internship-portal/src/App.tsx'}, {'path': 'README.md'}]}
    text = describe_repository('reshma', 'SIH', snapshot)
    assert text.startswith('Source code and documentation in GitHub repository reshma/SIH')
    assert 'PlacementMNIT, internship-portal' in text and '.md' in text
