"""The local run viewer behind `acceptance ui` (#457).

A read-only server on 127.0.0.1 that serves the bundled front end from
`static/` and a JSON API over run records. Nothing in the review pipeline
imports this package: `check` and `decompose` neither start nor need it, and
the CLI imports it only when the `ui` command is given.
"""
