# Audit logs

The Logs view searches the current shop's recorded business changes by event type, entity type,
or description. Results are newest first, paginated, and include the recorded before/after state
and metadata when present. Logs are read-only and do not calculate inventory or financial balances.

The API scopes every query to the active shop context. Actor details appear when the event includes
an actor ID; anonymous demo operations remain unattributed until identity is implemented.
