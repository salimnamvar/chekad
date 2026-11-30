# Architecture

Use the dependency directions in [target architecture](../../docs/architecture.md). Keep domain types independent of collection, recording, analytics and display. Build optional dependencies at their actual consumption boundary. Keep engines independent of recording and UI, and keep the CLI a composition boundary. Use explicit ownership of sessions, clocks and resources. Register new layers in the architecture test as they are introduced. Add modules when they have a caller and a verifiable responsibility.
