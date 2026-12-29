# Security policy

WasItRed is an alpha, local-only tool. It is **not** a security
certification, scanner, or merge gate, and a `RED_TO_GREEN` receipt
does not establish that a patch is safe or correct.

## Safety model

- WasItRed reads git history and JUnit XML locally. It makes no
  network calls and sends no telemetry.
- `--command` executes the command you give it, in git worktrees,
  with your permissions. Only run commands you trust, on repositories
  you trust. Treat claim files and test commands from untrusted
  sources as untrusted code.
- The GitHub Action passes inputs to the shell only through
  environment variables, and defaults to report-only. Still, the
  `command` input executes with workflow permissions: never build it
  from untrusted PR titles, bodies, or branch names, and keep
  workflow permissions least-privilege (`contents: read` suffices
  for the example).
- Receipts may contain file paths, test names, and failure messages
  from your test output. Review a receipt before attaching it to a
  public PR or issue.

## Reporting a vulnerability

If you find a way WasItRed itself can be made to execute unintended
commands, write outside its output paths, or produce a receipt that
materially misrepresents the executed evidence, please report it
privately via a GitHub security advisory on the repository rather
than opening a public issue with a working exploit. Include version
(`wasitred --version`), a minimal reproduction, and the receipt
produced.

Supported versions: latest alpha only.
