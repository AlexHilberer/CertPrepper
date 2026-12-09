"""Builds the MCP server: the OAuth endpoints, the sign-in pages and the tools, as one web application."""

import os
from pathlib import Path
from urllib.parse import urlparse

from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from mcp_server.login import register_routes
from mcp_server.provider import SCOPE, Provider
from mcp_server.tools import register_tools

INSTRUCTIONS = (Path(__file__).with_name("instructions.md")).read_text(encoding="utf-8").strip()


def build_app(public_url=None, identity=None):
    """The ASGI application. `public_url` is where assistants reach the server; `identity` is "local" (default,
    a password form) or the dotted path of an external identity class (see `login.register_routes`).
    """
    public_url = (public_url or os.environ["MCP_PUBLIC_URL"]).rstrip("/")
    identity = identity or os.environ.get("MCP_IDENTITY", "local")
    provider = Provider(public_url)
    server = MCPServer(
        "CertPrepper",
        title="CertPrepper exam practice",
        instructions=INSTRUCTIONS,
        auth_server_provider=provider,
        auth=AuthSettings(
            issuer_url=public_url,
            resource_server_url=provider.resource_url,
            required_scopes=[SCOPE],
            validate_token_resource=True,
            client_registration_options=ClientRegistrationOptions(
                enabled=True, valid_scopes=[SCOPE], default_scopes=[SCOPE]
            ),
            revocation_options=RevocationOptions(enabled=True),
        ),
    )
    register_tools(server)
    register_routes(server, provider, identity)
    host = urlparse(public_url).netloc
    origins = [origin for origin in os.environ.get("MCP_ALLOWED_ORIGINS", "").split(",") if origin]
    app = server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True, allowed_hosts=[host], allowed_origins=origins
        ),
    )
    return app
