import pytest
from cse.account_resources import list_resources


def config(name='supabase'):
    return {'name':name,'transport':'http','url':'https://mcp.supabase.com/mcp?project_ref=abcdefghijklmnopqrst&read_only=true','headers':{'Authorization':'Bearer ${TEST_ACCOUNT_TOKEN}'}}


class Response:
    status_code=200
    headers={}
    def __init__(self,data,links=None): self.data=data; self.links=links or {}
    def json(self): return self.data


def test_supabase_lists_account_projects_with_existing_credential(monkeypatch):
    monkeypatch.setenv('TEST_ACCOUNT_TOKEN','private-account-token')
    def get(url,**kwargs):
        assert url == 'https://api.supabase.com/v1/projects'
        assert kwargs['headers']['Authorization'] == 'Bearer private-account-token'
        return Response([{'id':'abcdefghijklmnopqrst','name':'Production','status':'ACTIVE_HEALTHY','database':{'password':'never-return'}}])
    monkeypatch.setattr('cse.account_resources.httpx.get',get)
    result=list_resources(config())
    assert result['items'][0]['target'] == 'abcdefghijklmnopqrst'
    assert result['items'][0]['label'] == 'Production'
    assert 'never-return' not in str(result) and 'private-account-token' not in str(result)


def test_github_pages_all_accessible_repositories(monkeypatch):
    monkeypatch.setenv('TEST_ACCOUNT_TOKEN','private-account-token')
    def get(url,**kwargs):
        assert url == 'https://api.github.com/user/repos'
        assert kwargs['params']['page'] == 2
        return Response([{'full_name':'team/private-repo','private':True}],{'next':{'url':'https://api.github.com/user/repos?page=3'}})
    monkeypatch.setattr('cse.account_resources.httpx.get',get)
    cfg=config('github');cfg['url']='https://api.githubcopilot.com/mcp/readonly'
    result=list_resources(cfg,cursor='2')
    assert result['items'][0]['target'] == 'team/private-repo'
    assert result['next_cursor'] == '3'
    with pytest.raises(ValueError): list_resources(cfg,cursor='https://evil.test')


def test_drive_uses_read_only_mcp_and_keeps_pagination():
    calls=[]
    class Adapter:
        def read(self,tool,args):
            calls.append((tool,args))
            return 'Found 2 files:\nabc123 Project Plan (application/vnd.google-apps.document)\nfolder123 Workspace (application/vnd.google-apps.folder)\n\nMore results available. Use pageToken: next123'
    result=list_resources({'name':'gdrive','args':['@isaacphi/mcp-gdrive']},adapter=Adapter())
    assert calls == [('gdrive_search',{'query':'','pageSize':100})]
    assert result['items'][0]['target'] == 'abc123'
    assert result['items'][1]['kind'] == 'folder'
    assert result['next_cursor'] == 'next123'


def test_adapter_account_read_reuses_mcp_transport_and_rejects_writes(tmp_path):
    from mcp.server.mcpserver import MCPServer
    from mcp.types import ToolAnnotations
    from cse.mcp_sources import McpSourceRegistry
    server=MCPServer('drive-account')
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def gdrive_search(query:str,pageSize:int=100):
        return 'Found 1 files:\nfile123 Account note (text/plain)'
    @server.tool(annotations=ToolAnnotations(readOnlyHint=False))
    def delete_file(fileId:str): raise AssertionError('Must never call writes')
    registry=McpSourceRegistry(tmp_path/'sources.json')
    registry.add({'name':'gdrive','description':'Drive','transport':'stdio','command':'python','search_tool':'gdrive_search'})
    registry.bind_server('gdrive',server)
    try:
        result=list_resources(registry.entries['gdrive'],adapter=registry.adapter('gdrive'))
        assert result['items'][0]['label']=='Account note'
        with pytest.raises(ValueError): registry.adapter('gdrive').read('delete_file',{'fileId':'file123'})
    finally: registry.close()


def test_account_access_errors_do_not_expose_token(monkeypatch):
    monkeypatch.setenv('TEST_ACCOUNT_TOKEN','private-account-token')
    response=Response({'error':'private-account-token'});response.status_code=403
    monkeypatch.setattr('cse.account_resources.httpx.get',lambda *args,**kwargs:response)
    with pytest.raises(ValueError,match='Connected token cannot list') as error: list_resources(config())
    assert 'private-account-token' not in str(error.value)
