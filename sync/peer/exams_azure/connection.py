"""One Azure Storage client per service and account for the whole process, so connections and credentials are reused."""

import os

from azure.identity import ClientSecretCredential, DefaultAzureCredential, ManagedIdentityCredential

_clients = {}
CONNECTION = os.environ.get("STORAGE_CONNECTION_STRING", "")
ACCOUNT = os.environ.get("STORAGE_ACCOUNT_NAME", "")


def credential():
    """A service principal when its secret is set (the sync job), else the app's managed identity when Azure names it
    (no probing of other sources, which costs a cold start), else the default chain.
    """
    client_id = os.environ.get("AZURE_CLIENT_ID")
    secret, tenant = os.environ.get("AZURE_CLIENT_SECRET"), os.environ.get("AZURE_TENANT_ID")
    if client_id and secret and tenant:
        return ClientSecretCredential(tenant_id=tenant, client_id=client_id, client_secret=secret)
    return ManagedIdentityCredential(client_id=client_id) if client_id else DefaultAzureCredential()


def cached_client(kind, service_class, **options):
    """`STORAGE_CONNECTION_STRING` (Azurite or an account key) when set, else the account `STORAGE_ACCOUNT_NAME` with the managed identity."""
    connection, account = CONNECTION, ACCOUNT
    if not (connection or account):
        raise RuntimeError("Set STORAGE_CONNECTION_STRING (Azurite or an account) or STORAGE_ACCOUNT_NAME (managed identity)")
    key = (kind, connection, account)
    if key not in _clients:
        _clients[key] = (
            service_class.from_connection_string(connection, **options)
            if connection
            else service_class(f"https://{account}.{kind}.core.windows.net", credential=credential(), **options)
        )
    return _clients[key]
