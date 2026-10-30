"""Small real stdio MCP server used by the registry integration test."""
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
server = MCPServer('stdio fixture')

@server.tool(annotations=ToolAnnotations(readOnlyHint=True))
def search(query: str, limit: int = 10) -> dict:
    return {'items': [{'number': 1234, 'title': query, 'body': 'Found over stdio', 'url': 'https://example.org/1234'}][:limit]}

if __name__ == '__main__':
    server.run()
