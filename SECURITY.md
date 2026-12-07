# Security

## Reporting a vulnerability

Please report security problems privately, not in a public issue:
**[open a private report](https://github.com/saurabh-oss/archilens/security/advisories/new)**
(GitHub private vulnerability reporting). Include the version (`archilens --version` or the action
version), what an attacker could do, and the steps to reproduce.

You'll get an acknowledgement within a few days. Fixes ship in a patch release, and the advisory is
published once a fixed version is out. Reporters are credited unless they'd rather not be.

## Supported versions

Only the latest release gets security fixes. ArchiLens is 0.x, so upgrading is the fix:
`pip install -U archilens`, and the newest `@vX.Y.Z` of the action.

## What ArchiLens does with your code and keys

These are the places worth scrutinising, and what ArchiLens does at each.

**Static analysis is local.** `analyze`, `check`, `diff` and `history` read your repository and Git
objects on the machine they run on. Nothing is sent anywhere unless AI is turned on.

**AI is opt-in, and only sends what is documented.** Without an API key, or with `--no-ai`, no model is
called. With a key, ArchiLens sends module outlines (signatures, no bodies), the source of detected
entry-point files, and, for `diff --ai`, the change table, the list of changed file paths and outlines
of new modules. The README lists exactly what each feature sends, under "What is sent to the model".
Answers are cached in `~/.archilens/ai_cache.db`; the MCP server caches snapshots in
`~/.archilens/snapshots.db`.

**The GitHub Action and your API key.** The action is off for AI by default (`enable-ai: "false"`).
When you turn it on, your key is a secret in your own repository and is passed, as an environment
variable, only to the two steps that call the model; it is billed to your account. GitHub does not
pass secrets to workflows triggered by pull requests from forks, so an outside contributor's PR cannot
spend your key; it gets the static report.

**Text posted to pull requests is treated as untrusted,** whether a model wrote it or it came from
the repository (file, class and module names). Code in a pull request can try to steer the model, and
a file can be named anything. Before the comment is posted, every such string is put on one line, HTML
is escaped, links, images and bare URLs are neutralised, and `@mentions` and issue references are
broken so nobody is notified. None of it can change the action's violation count. The rule checks and
`fail-on-violations` never depend on model output. The action only ever updates a comment its own
token wrote.

**Local servers bind to localhost.** `archilens serve` (the viewer) and `archilens serve-mcp
--transport sse` listen on `127.0.0.1` by default. On loopback the viewer answers only requests
addressed to `127.0.0.1`, `localhost` or `[::1]`, so a web page open in your browser cannot read it by
pointing its own host name at your machine. Binding either server to another interface exposes your
repository's architecture, and the viewer's re-analyse endpoint, to that network; neither has
authentication.

## Analysing a repository you don't trust

ArchiLens reads a repository; it does not run its code, its build or its hooks. A repository can
still be hostile in what it contains, and these are the defences:

- **Only files inside the repository are read.** A symbolic link that leads outside it is skipped.
- **Only the directory you chose is written.** `diagrams.output_dir` in the repository's own config
  must stay inside the repository; `--output` on the command line is your choice and may point
  anywhere. `diff` and `history` extract Git trees into temporary directories and refuse any entry
  whose path would leave them.
- **On Windows, `git` is never taken from the current directory.** Windows looks there before `PATH`,
  and the current directory is usually the repository.
- **Names can't add lines or directives to what ArchiLens writes.** A file whose name contains a
  newline or other control character is skipped. Text placed in Mermaid, D2 and PlantUML diagrams is
  escaped, so a name cannot become a PlantUML `!include`, a function call such as `%getenv`, an image
  fetch or a Mermaid directive.
- **A crafted file can't stall the analysis** through the patterns ArchiLens uses to read it.

Two things remain yours to decide:

- **Rendering.** PlantUML can read local files and fetch URLs while it renders. ArchiLens escapes what
  it writes, but if you render `.puml` files from a source you don't trust at all, run PlantUML with
  `PLANTUML_SECURITY_PROFILE=SANDBOX`.
- **What an AI agent reads.** The MCP server returns names and summaries from the repository to your
  coding agent. Like any file the agent opens, that text can contain instructions; treat a repository
  you don't trust accordingly.

## The rules file comes from the pull request

On a pull request, the action reads `.archilens.yml` from the pull request itself. That is what lets
a PR add a module and its capability together, and it means **a PR can also remove or relax the rules
that judge it**, or exclude the files that break them. ArchiLens cannot prevent that from inside the
pull request, so it makes it visible: when `.archilens.yml` differs between the base and the head,
the comment opens with a notice saying so.

If your rules are a gate and not only a report, protect the file the way you protect your workflows:
add `.archilens.yml` to `CODEOWNERS` and require a code-owner review on your default branch.
