"""Read account resource listings without changing the selected context source."""
import json
import re
import httpx
from cse.mcp_selection import provider
from cse.mcp_sources import substitute


def account_provider(config):
    kind=provider(config)
    if kind: return kind
    if 'githubcopilot.com' in config.get('url','') or any('github-mcp-server' in arg for arg in config.get('args',[])) or config.get('name','').lower().startswith('github'):
        return 'github'
    return None


def list_resources(config, cursor='', adapter=None):
    kind=account_provider(config)
    if not kind: raise ValueError('Account browsing is supported for GitHub, Supabase and Google Drive')
    if not isinstance(cursor,str) or len(cursor)>2048: raise ValueError('Invalid account listing cursor')
    if kind == 'gdrive':
        args={'query':'','pageSize':100}
        if cursor: args['pageToken']=cursor
        data=adapter.read('gdrive_search',args)
        text=data if isinstance(data,str) else json.dumps(data)
        items=[]
        for line in text.splitlines():
            match=re.fullmatch(r'([A-Za-z0-9_-]+) (.+) \(([^()]+)\)',line)
            if match:
                fid,name,mime=match.groups()
                items.append({'id':fid,'label':name,'target':fid,'kind':'folder' if mime=='application/vnd.google-apps.folder' else 'file'})
        more=re.search(r'More results available\. Use pageToken: (\S+)',text)
        if not items and not re.search(r'Found 0 files:',text):
            raise ValueError('Drive server returned an unsupported file listing')
        return {'provider':kind,'items':items,'next_cursor':more[1] if more else None}
    cfg=substitute(config)
    headers=cfg.get('headers',{})
    authorization=next((v for k,v in headers.items() if k.lower()=='authorization'),None)
    if not authorization and kind=='github':
        env=cfg.get('env',{})
        token=env.get('GITHUB_PERSONAL_ACCESS_TOKEN') or env.get('GITHUB_TOKEN')
        if token: authorization='Bearer '+token
    if not authorization: raise ValueError('Account browsing requires the connected account access token')
    headers={'Authorization':authorization,'Accept':'application/json'}
    if kind=='supabase':
        if cursor: raise ValueError('Invalid Supabase listing cursor')
        url='https://api.supabase.com/v1/projects'; params={}
    else:
        if cursor and (not cursor.isdigit() or not 1<=int(cursor)<=10000): raise ValueError('Invalid repository page')
        page=int(cursor or '1')
        url='https://api.github.com/user/repos'
        params={'per_page':100,'page':page,'sort':'updated','affiliation':'owner,collaborator,organization_member'}
    try:
        response=httpx.get(url,headers=headers,params=params,timeout=20,follow_redirects=False)
    except httpx.HTTPError:
        raise ValueError('Could not reach account service. Try again.') from None
    if response.status_code in (401,403):
        raise ValueError('Connected token cannot list this account. Check token access and permissions.')
    if response.status_code!=200: raise ValueError('Account listing failed. Try again shortly.')
    data=response.json()
    if not isinstance(data,list): raise ValueError('Account returned an unsupported resource listing')
    if kind=='supabase':
        items=[{'id':p.get('ref') or p['id'],'label':p.get('name') or p.get('ref') or p['id'],
                'target':p.get('ref') or p['id'],'kind':'project','status':p.get('status','')} for p in data]
        more=None
    else:
        items=[{'id':p['full_name'],'label':p['full_name'],'target':p['full_name'],'kind':'repository',
                'status':'Private' if p.get('private') else 'Public'} for p in data]
        more=str(page+1) if response.links.get('next') else None
    return {'provider':kind,'items':items,'next_cursor':more}
