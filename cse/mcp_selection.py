"""Validate user-selected Drive files and Supabase project scopes."""
import copy
import re
from urllib.parse import parse_qs, urlsplit


def provider(config):
    if 'mcp.supabase.com' == urlsplit(config.get('url','')).hostname:
        return 'supabase'
    if config.get('name','').lower() == 'gdrive' or any('mcp-gdrive' in arg for arg in config.get('args',[])):
        return 'gdrive'
    return None


def drive_file_id(target):
    value = target.strip()
    if value.startswith(('https://','http://')):
        url = urlsplit(value)
        if url.scheme != 'https' or url.hostname not in ('drive.google.com','docs.google.com') or url.username or url.password:
            raise ValueError('Use a Google Drive file URL or file ID')
        match = re.fullmatch(r'/(?:file|document|spreadsheets|presentation)/d/([A-Za-z0-9_-]+)(?:/.*)?',url.path)
        value = match[1] if match else (parse_qs(url.query).get('id',[''])[0] if url.path == '/open' else '')
    if not re.fullmatch(r'[A-Za-z0-9_-]{3,200}',value):
        raise ValueError('Enter a Drive file link or ID; folder links are not supported')
    return value


def project_ref(target):
    value = target.strip().rstrip('/')
    if value.startswith(('https://','http://')):
        url = urlsplit(value)
        if url.scheme != 'https' or url.username or url.password or url.port or url.query or url.fragment:
            raise ValueError('Use a Supabase project URL or project reference')
        match = re.fullmatch(r'([a-z0-9]{20})\.supabase\.co',url.hostname or '')
        dashboard = re.fullmatch(r'/dashboard/project/([a-z0-9]{20})(?:/.*)?',url.path)
        value = match[1] if match and url.path in ('','/') else dashboard[1] if url.hostname == 'supabase.com' and dashboard else ''
    if not re.fullmatch(r'[a-z0-9]{20}',value):
        raise ValueError('Enter a Supabase project URL or its 20-character project reference')
    return value


def selection_for(config):
    kind = provider(config)
    if kind == 'gdrive':
        return {'provider':kind, 'file_id':config.get('extra_args',{}).get('fileId','')}
    if kind == 'supabase':
        from cse.mcp_sources import substitute
        raw = parse_qs(urlsplit(config.get('url','')).query).get('project_ref',[''])[0]
        try: raw = substitute(raw)
        except ValueError: raw = ''
        return {'provider':kind,'project_ref':raw,'schemas':config.get('extra_args',{}).get('schemas',['public'])}
    return None


def configure_selection(config, target, schemas='public'):
    cfg = copy.deepcopy(config)
    kind = provider(cfg)
    cfg['query_arg'] = None
    cfg['enabled'] = True
    cfg.pop('query_prefix',None)
    cfg.pop('field_map',None)
    if kind == 'gdrive':
        fid = drive_file_id(target)
        cfg.update(adapter='gdrive_file',search_tool='gdrive_read_file',extra_args={'fileId':fid},
                   description=f'Google Drive document contents for selected file {fid}',
                   note='Reads selected file through connected MCP. Content search is limited to 250,000 characters.')
    elif kind == 'supabase':
        ref = project_ref(target)
        parts = [s.strip() for s in schemas.split(',')]
        if not 1 <= len(parts) <= 10 or any(not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,62}',s) for s in parts):
            raise ValueError('Enter up to 10 schema names, separated by commas')
        cfg.pop('adapter',None)
        cfg.update(url=f'https://mcp.supabase.com/mcp?project_ref={ref}&read_only=true&features=database',
                   search_tool='list_tables',extra_args={'schemas':list(dict.fromkeys(parts)),'verbose':True},
                   description=f'Supabase table structure: columns, keys and relationships in project {ref}, schemas {", ".join(parts)}',
                   note='Read-only table structure. Does not read table rows.')
    else:
        raise ValueError('Select a connected Google Drive or Supabase source')
    return cfg


def readable_drive_text(data):
    """The Drive MCP returns binary files as base64, without a MIME field."""
    import base64
    import json
    from pathlib import Path
    from cse.uploads import parse_document, read_scanned_pdf
    text = data if isinstance(data,str) else json.dumps(data,ensure_ascii=False)
    match = re.fullmatch(r'Contents of (.+?):\n\n(.*)',text,re.S)
    if not match:
        if not text.strip(): raise ValueError('Selected Drive file is empty')
        return text
    name, content = match.groups()
    suffix = Path(name).suffix.lower()
    if suffix in ('.pdf','.docx'):
        try: binary = base64.b64decode(content,validate=True)
        except ValueError: raise ValueError('Drive document is too large or could not be decoded') from None
        if suffix == '.pdf':
            content = '\n\n'.join(read_scanned_pdf(binary))
        else:
            content = parse_document(name,binary)
    elif suffix in ('.png','.jpg','.jpeg','.gif','.webp','.zip','.xlsx','.pptx','.doc','.mp4','.mp3','.exe','.bin'):
        raise ValueError('Choose a Google Doc, Sheet, Slide, text file, PDF or DOCX document')
    elif re.fullmatch(r'[A-Za-z0-9+/=]{64,}',content):
        try:
            decoded = base64.b64decode(content,validate=True)
            if b'\x00' in decoded or decoded.startswith((b'PK',b'\x89PNG',b'\xff\xd8')):
                raise ValueError('Selected Drive file is not a supported text document')
        except (ValueError,UnicodeError) as exc:
            if 'not a supported' in str(exc): raise
    if not content.strip(): raise ValueError('No readable text in selected Drive document')
    return f'{name}\n\n{content}'
