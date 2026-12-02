# Architecture

Use the dependency directions in [profiling component model](../../docs/c4/03-1-profiling-execution-components.puml) and [analysis component model](../../docs/c4/03-2-analysis-application-components.puml). Keep domain types independent of collection, recording, analytics and display. Build optional dependencies at their actual consumption boundary. Keep engines independent of recording and UI, and keep the CLI a composition boundary. Use explicit ownership of sessions, clocks and resources. Register new layers in the architecture test as they are introduced. Add modules when they have a caller and a verifiable responsibility.

Keep the standalone PlantUML models under `docs/` aligned with each shipped behavior change and verify contracts with automated tests. Keep roadmap sequencing in GitHub issues. Keep diagram rendering optional and free of network includes.

Treat unlicensed legacy source and assets as ineligible for redistribution until the rights holder grants written clearance and license compatibility is verified. Repository access and commit history do not establish rights. Review independently authored replacements and verify publication rights before release.

Use C4-PlantUML macros from PlantUML's bundled standard library for C4 views and native PlantUML notation for UML and data models. Keep diagrams free of note boxes and prose callouts. Express contracts through the diagram's own elements, relationships, constraints, transition guards and messages.
