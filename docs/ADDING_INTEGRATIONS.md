# Adding an integration (connector)

Connectors represent external services on the Connections page and own their
credentials. Tools that use the service are added separately (see
ADDING_TOOLS.md) and receive the connector's client via constructor injection.

## Contract

`src/shilex/integrations/base.py`:

```python
class Connector(Protocol):
    id: str

    def status(self) -> ConnectorStatus: ...
    async def connect(self, secret: str | None = None) -> TestOutcome: ...
    async def disconnect(self) -> None: ...
    async def test(self) -> TestOutcome: ...
```

`ConnectorStatus` drives the card: state (`connected`, `disconnected`,
`needs_attention`, `unavailable`), detail text, and which buttons appear
(`can_connect`, `can_test`, `can_disconnect`, `connect_kind`).

## Steps

1. Create `src/shilex/integrations/<service>/` with `connector.py` and a thin
   client wrapper. Keep vendor SDK imports inside this package.
2. Store tokens only through `CredentialStore` with a new `CredentialKey`.
3. For Google/Microsoft use OAuth (installed-app flow, PKCE, loopback
   redirect, minimal scopes). Never accept a password.
4. Register the connector in `app/bootstrap.py` (replacing its
   `PlannedConnector` placeholder) and call `connectors.notify_changed(id)`
   whenever status changes.
5. Add a diagnostics check if the service has its own health signal.
6. Add the service's tools with correct risk levels — anything that sends,
   publishes or edits must use `EXTERNAL_COMMS` or higher.
7. Tests: connector status transitions, token storage via
   `MemoryCredentialStore`, and tools through the executor with a fake client.

## App connectors (Premiere Pro, VS Code, …)

Treat desktop-app automation as connectors + playbooks (Milestone 3), not as
special cases in the core. The core must not import app-specific code.
