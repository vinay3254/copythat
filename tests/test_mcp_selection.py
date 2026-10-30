import pytest
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from cse.mcp_sources import McpSourceRegistry
from cse.mcp_selection import configure_selection, selection_for


def drive():
    return dict(name='gdrive', description='Drive metadata', transport='stdio', command='npx', args=['@isaacphi/mcp-gdrive'], enabled=True, search_tool='gdrive_search', query_arg='query')


def supabase():
    return dict(name='supabase', description='Database schema', transport='http', url='https://mcp.supabase.com/mcp?project_ref=abcdefghijklmnopqrst&read_only=true&features=database', headers={'Authorization':'Bearer ${SUPABASE_ACCESS_TOKEN}'}, enabled=True)


def test_drive_selection_uses_file_content_tool_and_validates_urls():
    cfg = configure_selection(drive(), 'https://drive.google.com/file/d/abc_123-xyz/view')
    assert cfg['adapter'] == 'gdrive_file'
    assert cfg['search_tool'] == 'gdrive_read_file'
    assert cfg['extra_args'] == {'fileId':'abc_123-xyz'}
    assert cfg['query_arg'] is None
    assert selection_for(cfg)['file_id'] == 'abc_123-xyz'
    for target in ('https://evil.test/file/d/abc', 'https://drive.google.com/drive/folders/abc', '../abc', ''):
        with pytest.raises(ValueError): configure_selection(drive(),target)
    assert configure_selection(drive(),'https://docs.google.com/document/d/doc_id/edit')['extra_args']['fileId'] == 'doc_id'


def test_supabase_selection_preserves_credentials_and_scopes_schema():
    cfg = configure_selection(supabase(), 'https://zyxwvutsrqponmlkjihg.supabase.co', 'public, analytics')
    assert cfg['headers'] == supabase()['headers']
    assert 'project_ref=zyxwvutsrqponmlkjihg&read_only=true' in cfg['url']
    assert cfg['search_tool'] == 'list_tables'
    assert cfg['extra_args'] == {'schemas':['public','analytics'], 'verbose':True}
    assert cfg['query_arg'] is None
    assert selection_for(cfg)['project_ref'] == 'zyxwvutsrqponmlkjihg'
    for target in ('http://evil.test', 'bad', 'https://user:pass@zyxwvutsrqponmlkjihg.supabase.co'):
        with pytest.raises(ValueError): configure_selection(supabase(),target)
    with pytest.raises(ValueError): configure_selection(supabase(),'zyxwvutsrqponmlkjihg','public; DROP TABLE x')


def test_drive_content_search_reads_beyond_first_chunks(tmp_path):
    server=MCPServer('drive')
    calls=[]
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def gdrive_read_file(fileId: str):
        calls.append(fileId)
        return 'Ordinary introductory text. ' * 1800 + '\nSPECIALNEBULA is the launch code.'
    registry=McpSourceRegistry(tmp_path/'sources.json')
    registry.add(configure_selection(drive(),'abc_123-xyz'))
    registry.bind_server('gdrive',server)
    try:
        rows=registry.search('gdrive','SPECIALNEBULA',1)
        assert calls == ['abc_123-xyz']
        assert rows and 'SPECIALNEBULA' in rows[0].text
        assert 'https://drive.google.com/file/d/abc_123-xyz/view' in rows[0].text
    finally: registry.close()


def test_drive_binary_pdf_is_extracted_instead_of_indexing_base64(monkeypatch):
    import base64
    from cse.mcp_selection import readable_drive_text
    monkeypatch.setattr('cse.uploads.read_scanned_pdf',lambda data: ['Actual page text'] if data.startswith(b'%PDF-') else [])
    payload = base64.b64encode(b'%PDF-1.7 fake').decode()
    assert 'Actual page text' in readable_drive_text('Contents of guide.pdf:\n\n'+payload)
    with pytest.raises(ValueError): readable_drive_text('Contents of image.png:\n\niVBORw0KGgoAAAANSUhEUg==')
