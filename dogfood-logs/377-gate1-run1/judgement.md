# #377 Gate 1, run 1 — judgement

Data only (owner's 2026-12-11 rule: Gate 1 is not a gate). Run `fb028aa4bafaf374`,
$0.0264, decomposed from the main checkout's tool.

The breakdown is accurate. Seven obligations: gitignored files excluded,
`.acceptance/ignore` matches excluded, the ignore file read the same way the diff
code reads it, discovery still works outside Git, the fixed folder list still
applies outside Git, and two scope exclusions. Nothing invented, nothing missing.
The Context section was correctly set aside as background (two units), and no
open questions were raised.

Nothing surprising. One mild observation: "Discovery must keep working on a
directory that is not a Git repository; there the existing fixed list ... still
applies" was split into two obligations, which is a fair reading of two
separable behaviours rather than a duplicate.

The first two attempts failed with a connection error inside the sandbox; the
run succeeded with the sandbox off (TLS), as CLAUDE.md predicts for live calls.
