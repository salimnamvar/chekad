# Python safe coding

Use complete Python 3.13 annotations and Google-style docstrings. Name arguments with `a_` or `_a_` for intentionally unused parameters. Use `self` and `cls` conventionally. Use snake_case and PascalCase for classes. Avoid Any, casts and type ignores as workarounds. Validate meaningful values rather than reimplementing the type system.

A fallible Chekad operation returns `tuple[str, T | None]` or `tuple[str, None]`. Success is `("success", output)`; failure carries a specific message and a neutral `None` output. Preserve lower-level messages and add context when it helps diagnosis. Give each function at most one explicit return at the normal exit.

For dependent fallible stages, initialize `msg = "success"`, the typed neutral output and `b_continue = True`. Validate input, set the message and clear `b_continue` on failure, guard subsequent dependent stages, and perform required cleanup independently. Simple helpers, properties and constructors need only the state they use.

Catch specific exceptions at the narrowest meaningful boundary. Prohibit bare catches, unjustified broad catches, silent swallowing, assertions for public validation, explicit raises for routine failure, and direct process exits in the library. Explicit raises are reserved for designated entry points and ValueError guards in dataclass `__post_init__` methods backed by a `create` classmethod that catches the invariant error and returns status. The AST rule checks structure; reviewers and tests check semantics.

Return the instrumented callable's original value and let its exceptions and cancellation propagate naturally. Preserve metadata and coroutine behavior. Restore tracing and resources in cleanup; channel diagnostics through a caller-provided status sink so profiling failures cannot replace the application's outcome. Verify error containment at the instrumentation boundary.

Prohibit mutable defaults, wildcard imports, uncontrolled module state, import-time file creation or logging setup, stream replacement, unnecessary dynamic imports, sys.path changes, machine-specific paths, unexplained constants and duplicated validation. Document supported behavior and keep incomplete interfaces private.
