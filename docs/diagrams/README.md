# Architecture diagrams

The master architecture and sequence diagram are in [../architecture.md](../architecture.md).

When adding diagrams, keep them synchronized with the actual implementation. In particular:

- The default speech path is browser Web Speech API.
- The rule parser runs before optional LLM parsing.
- The optional local model is started by the `local-ai` Docker Compose profile.
- Catalogue matching and validation remain backend responsibilities.
- Stock writes occur only after proposal confirmation.
- WhatsApp integration creates a click-to-chat draft; it does not send messages.
