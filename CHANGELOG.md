# Changelog

All notable changes to ArchiLens are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [Unreleased]

---

## [0.19.1] — 2026-12-10

### Fixed
- **The viewer's module graph piled modules on top of one another.** Its force-directed layout ran
  with gravity at 80 times the default, which pulled every module into the centre, and capability
  boxes overlapped each other. The graph now opens on a layered layout computed on the server:
  - **Rows are dependency depth:** a module sits above the modules it depends on, so entry points
    are at the top, the foundations at the bottom, and arrows point down. Modules on a dependency
    cycle share a row.
  - **Columns are capabilities:** each capability is a lane whose box spans the rows its modules
    occupy. Modules with no capability share a lane without a box.
  - **Nothing overlaps, by construction,** and the picture is the same on every load. Measured in
    a browser on ArchiLens, Django, NestJS and Now in Android (100 modules): no overlapping boxes,
    where the force layout had 8 to 14 overlapping pairs on the larger three.
- A module's box is sized to its label, which now shows its lines of code on a second line. Boxes
  used to be sized by lines of code, so a long name ran outside a small box.
- The force-directed layout is still in the menu, with sane settings; a capability that matches no
  module no longer draws an empty box.

---

## [0.19.0] — 2026-12-08

### Added
- **Kotlin.** ArchiLens parses Kotlin with Tree-sitter and resolves its imports, so a Kotlin project
  gets dependencies, components and rule checks where it used to get modules with nothing between
  them. Contributed by [hiteshchouhan22](https://github.com/hiteshchouhan22) in
  [#44](https://github.com/saurabh-oss/archilens/pull/44), for
  [#31](https://github.com/saurabh-oss/archilens/issues/31).
  - **One index for Kotlin and Java:** a Kotlin file can import a Java class and the other way
    round, so mixed projects resolve across both languages.
  - **Classes, interfaces and objects** are components, with inheritance read from Kotlin's
    `class A : B(), C`. A file's top-level functions are a component, as in other languages.
  - **Imports of top-level functions, extension functions, properties and type aliases resolve**
    (`import com.acme.util.formatPrice`), not only imports of classes. On Now in Android that is
    179 more imports and 49 more module dependencies than classes alone find.
  - **`private fun` is private:** Kotlin says so with a keyword, not a leading underscore, and such
    a function is not listed as part of its file's interface. `internal` counts as public.
  - Third-party Kotlin imports reveal external systems through the JVM catalog
    (`org.springframework.kafka` means Kafka).

### Changed
- The default install is 35 MB and 23 packages (was 31 MB and 22): the Kotlin grammar.

---

## [0.18.3] — 2026-12-07

A security release, from a review of the whole project. Upgrade if you run ArchiLens on
repositories you did not write, on Windows, or in CI on pull requests from other people.

### Security
- **Windows: a `git.exe` in the analysed repository could be run.** Windows looks for a program in
  the current directory before `PATH`, and ArchiLens is usually started inside the repository it
  analyses. ArchiLens now turns that lookup off for itself and the programs it starts.
- **`diff` and `history` could write files outside their temporary directory** from a Git tree
  with an entry named `..`, with GitPython older than 3.2.0. Every extracted path is now checked,
  and the minimum GitPython is 3.2.0.
- **A symbolic link in a repository was followed outside it,** so the linked file was analysed and,
  with AI on, could be sent to the model as an entry point. Links that leave the repository are
  skipped.
- **PlantUML output could carry directives.** A file name with a newline could put `!include` at
  the start of a line, and names or config text passed through `%getenv(...)`, `<img:URL>` and
  `[[links]]`, which PlantUML acts on when someone renders the file. All such text is now escaped,
  and files whose names contain control characters are skipped.
- **Mermaid and Markdown output could be reshaped by a name.** A multi-line `project.name` could put
  its own diagram first in a generated file (the viewer showed it), and `%%{init}%%` in a name
  restyled a diagram. Names from the config are single-line, headings are escaped, and `%` is
  written as a character code.
- **The pull-request comment could be forged or abused.** A file name could add lines that looked
  like rule violations and changed the action's count; model text could carry links, bare URLs and
  issue references; and the action updated the first comment containing its heading, whoever
  wrote it. Repository text is now escaped like model text, links and references are neutralised,
  and the action only updates a comment its own token wrote.
- **The viewer could be read by a web page in your browser** (DNS rebinding), and any site could
  trigger a re-analysis with a GET. On loopback it now answers only to loopback host names,
  refresh is a POST with a header, and its two scripts are pinned to exact versions with integrity
  hashes.
- **A crafted file could stall the analysis.** The dynamic-import pattern added in 0.18.1 took
  exponential time on a run of comments; three other patterns were quadratic. All are linear now.
- **`diagrams.output_dir` in a repository's config could point outside the repository.** It must
  now stay inside; `--output` on the command line may still point anywhere.
- Action inputs reach the shell through the environment, never pasted into a script.
- The model SDK's debug log, which prints whole prompts, no longer reaches CI logs through the
  action's `--verbose`.
- Minimum versions raised to ones with the relevant fixes: GitPython 3.2.0, Flask 3.1.3, Werkzeug
  3.1.6, mcp 1.30.0.

### Added
- **A notice when a pull request changes `.archilens.yml`.** The rules file is read from the pull
  request, so a PR can remove the rule it breaks. The report now opens by saying the file differs.
  [SECURITY.md](SECURITY.md) explains this and recommends `CODEOWNERS` for the file.
- [SECURITY.md](SECURITY.md) has a section on analysing a repository you don't trust.

### Fixed
- **`contests.py` was treated as a test file,** and so left out of the analysis and the rules, as
  was any file whose name ended in `tests` or `specs` (`latest_specs.py`) or began with `tests`
  (`testsuite.py`). Only whole-word test names count now: `test_x`, `x_test`, `x_tests`, `tests`,
  `x.test`, `x.spec`, `x_spec`, `spec_x`, `conftest`.
- **`<root>` vanished from the PR comment.** GitHub read the root module's name as an unknown HTML
  tag, so "New dependency: lib -> \<root>" lost its target.
- A project name containing `[/bold]` crashed the `analyze` summary.

### Changed
- The release workflow only publishes a tag that names the package version and points at a commit
  on `master`, and only the publishing job holds the PyPI permission.
- The README's hand-written workflow example uses least-privilege permissions and passes no API
  key to the pull-request job.

---

## [0.18.2] — 2026-11-20

### Added
- **`analysis.exclude_also`: leave out more without losing the defaults.** `analysis.exclude`
  replaces the default list, so a config that set it to one pattern of its own analysed
  `node_modules/`, `sample/` and everything else the defaults left out, and `archilens check` still
  passed. A contributor's NestJS config hit this: 86 modules where its header described 10.
  `exclude_also` adds to the defaults. `exclude` still replaces them, for analysing something the
  defaults leave out.
- [`docs/configs/nestjs.yml`](docs/configs/nestjs.yml), an example config written against
  nestjs/nest, by Taranemp. It uses `exclude_also`.

### Changed
- The README's example config showed a three-line `exclude:` list, which demonstrated the mistake.
  It shows `exclude_also` now, and the config `archilens init` writes says why its own list is
  written out in full.
- A pattern list given as one bare string (`exclude_also: "legacy/**"`) is read as one pattern.
  It used to be read letter by letter.

---

## [0.18.1] — 2026-11-15

### Fixed
- **Dynamic imports were ignored in JavaScript and TypeScript.** `import('./views/Home.vue')` is how
  Vue Router and React lazy routes load their pages, so the router's dependency on every page was
  missing. On vue-element-admin, 55 imports from the router to its views now count. Literal paths
  are read, including after a bundler comment such as `/* webpackChunkName: "home" */`; a template
  literal is skipped, since its path is known only at run time.
- **Packages loaded on demand are external systems too.** NestJS loads its transports with
  `() => import('kafkajs')`; with the config `init` writes, its L0 diagram went from no external
  systems to Kafka, MQTT, NATS, RabbitMQ and Redis. The same imports add 7 real dependencies between
  its packages, such as `core` loading `platform-express` as the default adapter.
- **The external-system catalog knew NATS only by its old npm package.** NATS.js 3 ships as
  `@nats-io/*` packages, which now count. MQTT brokers are new to the catalog (`mqtt`, `paho.mqtt`,
  `aiomqtt`, Eclipse Paho for Java and Go).

---

## [0.18.0] — 2026-11-14

### Added
- **Functions are components.** L2 used to draw classes only, so code written as functions had no
  component diagram: Express had none at all. Now a file's top-level functions are one component,
  named after the file and listing them. Express's `lib` is six boxes (`application.js` with `use`,
  `route`, `engine`…); ArchiLens itself went from 5 modules with an L2 diagram to all 12.
  - Methods and nested functions are not a file's functions. A file with public and private
    functions lists the public ones; beside a class, private helpers alone are not a second box.
  - A Vue or Svelte component lists the functions of its script.
- **JavaScript and TypeScript functions bound to a name are recognised:** `const f = () => {}`,
  `exports.f = function () {}` and `app.use = function use() {}`, as well as `function f() {}`.
- **L2 draws the imports between the files of a module,** as dashed arrows, beside inheritance. An
  import says which file uses which, not which class in it, so it is drawn from and to a file's
  functions or its only class.
- **`diagrams.l2_max_components`** (default 60, 0 = all). Above it, L2 draws the components with the
  most relationships inside the module and says so; the Mermaid output lists every component in a
  collapsible table.
- `archilens diff` and the PR comment report a new or removed file of functions. Imports inside a
  module are not reported: they change no dependency between modules.
- The MCP server's `L2:<module>` context lists each file's functions.

### Changed
- `archilens history` counts files of functions as components: the "Classes" column is now
  "Components", and "Modules + classes" in the report is "Modules + components". Dependency
  counts are unchanged.

### Fixed
- **L2 diagrams of very large modules did not render.** Django's `db` module has 617 components,
  more than Mermaid will draw; `l2_max_components` keeps every L2 within what renders.
- **A file path with brackets broke its box in Mermaid.** `routes/(app)/[id]/page.ts`, as SvelteKit
  and Next.js name route folders, was read as a method. Brackets, braces and `#` in a path are now
  written as character codes.
- **D2 failed on a name containing `$`,** which D2 reads as a substitution and JavaScript allows in
  names.
- The MCP server's L1 summary counted inheritance between classes among its "edges" and could list
  one under "Key Dependencies". It now counts dependencies between modules only.

---

## [0.17.0] — 2026-11-14

### Added
- **External systems are detected from third-party imports.** Without hand-written config, L0 used to
  be a single box; the imports ArchiLens already parsed were thrown away. Now a curated catalog of
  more than 40 systems across Python, npm, JVM and Go packages puts databases, caches, queues, cloud
  storage and well-known APIs on the L0 diagram, each with the modules that use it. No AI is involved.
  On Django it finds PostgreSQL, MySQL, Oracle, Redis, Memcached and SMTP; on Spring PetClinic, a SQL
  database.
  - Only imports that do not resolve to a file in the repository count, so a package of your own named
    `kafka` is not Kafka. Ordinary libraries are not systems, and tests don't count.
  - An ORM alone gives "SQL database" and `boto3` alone gives "AWS"; a specific driver or service
    replaces the generic entry.
  - A sub-package can be marked as not evidence: gin imports the MongoDB driver's `bson` package to
    encode BSON and never talks to MongoDB. Checking real projects caught this.
  - Declared `external_systems` win: a declared system replaces the detected one of the same name.
    `analysis.detect_external_systems: false` turns detection off.
- **`archilens diff` and the PR comment report external-system changes:** a change that starts using
  a system (a warning: "New external system: Stripe (external API), used by billing"), stops using
  one, or brings a new module to an existing one.
- The L0 diagram ends with a table of systems, their type, how each is known, and which modules use
  it. `init` lists what it detected, the `analyze` summary prints it, and the MCP server's L0 context
  includes it.
- External-system type `storage`, drawn as a cylinder like a database.

---

## [0.16.0] — 2026-11-14

More kinds of projects work. Each gap below was confirmed on a probe project or a real repository
(VitePress, the SvelteKit RealWorld app) before it was fixed.

### Added
- **Modern Node projects.** `.mjs`, `.cjs`, `.mts` and `.cts` files are source files. They were not
  recognised at all, so an ESM project came out as "No source files found".
- **Vue and Svelte.** Single-file components are read through their `<script>` blocks (TypeScript when
  a block says `lang="ts"`), with line numbers preserved. Each file is also a component on the L2
  diagram. Both project types used to find 0 files.
- **Framework import aliases** that no config file declares: `$lib` (SvelteKit; `$app` and `$env` stay
  external) and `@/`, `~/` (Vue CLI, Nuxt, Vite), relative to the nearest `package.json` or Svelte
  config. A project's own `tsconfig` paths are tried first. The SvelteKit RealWorld app went from 0
  dependencies to `src/routes → src/lib`.
- **A plain statement when a language isn't analysed.** C#, Kotlin, Rust, Ruby, PHP, C/C++, Swift and
  Scala files are grouped into modules, but their imports and classes are not read yet. That used to
  produce modules with nothing between them and no explanation. Now `init`, the `analyze` log (once per
  run) and a note under the module diagram say, for example, "Not analysed: 120 C# files".
- **Example configs for real projects** in `docs/configs/`: Spring, written against spring-petclinic
  (by hiteshchouhan22, #35), and Django, written against django/django (by Taranemp, #36). The first
  outside contributions to ArchiLens. Thank you both.

### Changed
- CI also runs the tests on Windows and macOS. Two Windows-only bugs had been found by hand.
- `init` names languages properly ("Found 4 Go files", not "4 go files").

---

## [0.15.1] — 2026-10-25

### Fixed
- **Diagram colors are readable in light and dark themes.** Measured with the WCAG contrast formula:
  - External systems were white text on `#999`, at 2.8:1; they are now slate `#64748b`, at 4.8:1.
  - Databases and ungrouped modules were 3.5:1; now 4.8:1.
  - The PR change diagram's "new" green was 3.4:1; the new, removed and resized colors now match
    GitHub's own palette, at 4.9:1 or better.
  - Every box now has an outline lighter than its fill, so boxes stay visible in GitHub's dark mode.
    The actor box used to be 1.9:1 against a dark page.
  - The same applies to Mermaid, D2 and PlantUML, and to the interactive viewer's capability colors,
    two of which were below 4.5:1 with their light text.
- Website: every diagram label was gray instead of white. The page's own `.node` class, used for the
  pipeline steps, also matched Mermaid's diagram nodes, so its muted text color applied to all
  labels. Renamed. An axe-core contrast audit of the page now reports no violations.

---

## [0.15.0] — 2026-10-25

### Changed
- **The module diagram (L1) stays readable on large projects.** Found on Django 6.1: 17 modules and
  109 dependencies, each with an "N imports" label, so Mermaid shrank the modules to tiny boxes under a
  wall of text.
  - Line width now shows how many imports a dependency carries: 1px for one, up to 4px for the
    heaviest in the diagram, on a log scale so the differences stay visible whether the heaviest is 5
    imports or 500. The labels are gone. All three formats: Mermaid `linkStyle`, D2
    `style.stroke-width`, PlantUML `thickness`.
  - Above `diagrams.l1_max_edges` (default 40; 0 draws all), L1 draws the heaviest dependencies, after
    first giving every module its strongest one so nothing looks unconnected, and says how many it
    left out.
  - Nothing is lost: the Mermaid L1 ends with a collapsible table of every dependency and its import
    count.

---

## [0.14.0] — 2026-10-25

Found by running ArchiLens the way a new user would on six more projects: Flask, FastAPI, Django,
Express, NestJS and Spring PetClinic.

### Changed
- **Example apps, docs and benchmarks no longer crowd the module diagram.** Root-level `examples/`,
  `example/`, `samples/`, `sample/`, `demo/`, `demos/`, `docs/`, `docs_src/`, `benchmarks/` and
  `benchmark/` are excluded by default. Express's L1 showed 26 example apps beside its one library;
  FastAPI's had 100 modules, about 80 of them documentation snippets. Only the root counts, so Java
  packages such as `com/example/demo` (Spring Initializr's default) and PetClinic's
  `org/springframework/samples` are unaffected.
- **`archilens init` also leaves out root `integration/`, `scripts/`, `tools/`, `fixtures/` and
  `playground/` folders**, visibly: each gets its own line in the written `exclude` list with the
  reason, and `init` says what it left out. On NestJS this drops 28 integration-test apps from the
  diagram. The written list now starts from the full default list; it had drifted and was missing
  `.venv`, `vendor`, `target`, `coverage` and others.
  Module counts after `init`: Express 27 → 2, FastAPI 100 → 7, NestJS 83 → 9, Flask 8 → 3.

### Fixed
- **`analyze` crashed on Windows when its output was redirected** (or on a Windows CI runner) for any
  repository large enough to show the progress spinner: the legacy cp1252 code page can't encode it,
  and the run died with `UnicodeEncodeError`. Characters the console can't show now print as `?`.

---

## [0.13.0] — 2026-10-25

Found by running ArchiLens on an outside project the way a new user would: gin-gonic/gin, Go.

### Fixed
- **`archilens init` broke analysis of Go, Rust, C# and other projects.** The config it wrote had an
  active `languages: ["python", "typescript", "java"]`, so on gin `analyze` found 0 files and
  `check` passed against nothing. It also wrote a fictional order-management example as live
  config: PostgreSQL, Redis, Stripe and SendGrid appeared on every new user's L0 diagram.
  `init` now runs a quick static discovery and writes a config for the repository:
  - its name, the languages found, and its modules by size;
  - only settings true for any repository (two generic rules) are active;
  - capabilities, external systems, a module rule and a capability rule are commented examples built
    from the real module paths.
  On gin it now finds all 99 Go files in 8 modules.
- **A config section whose contents are all commented out no longer crashes.** Such a section is YAML
  null; `evolution:`, `analysis:`, `ci:` and the others now fall back to their defaults.
- Module names keep their capitals: `ginS` is shown as "GinS", not "Gins", and `REST-API` stays
  "REST API".
- Dependency changes in the report read `orders -> payments` instead of
  `module:orders -> module:payments (dependency)`.

### Added
- **The AI answer cache deletes answers unused for 90 days**, once per run, so the file doesn't grow
  forever on a developer machine or in the action's CI cache. Older cache files are migrated in place.
- Screenshots of a real PR comment in the README and on the website (`docs/images/`). The new
  `scripts/pr_comment_screenshot.py` takes them from any public PR.

---

## [0.12.0] — 2026-10-25

### Added
- **AI usage is reported.** The AI client totals requests, cache hits and tokens. Input includes
  prompt-cache reads and writes, and output includes thinking. `analyze` logs the totals, and the
  `diff --ai` report and PR comment credit them under the summary, e.g. *AI usage: 1 request: 1,039
  input and 275 output tokens*. Tokens, not dollars, because prices change.
- **The GitHub Action keeps the AI answer cache between runs.** With `enable-ai`, it restores and
  saves `~/.archilens/ai_cache.db` with `actions/cache`. A re-run, or a push that doesn't change
  what a request contains, is answered from the cache at no cost. That matters most with
  `ai-diagrams`, whose module summaries rarely change.

### Changed
- CI lints `tests/` and `scripts/` as well as `archilens/`. The older test files' unused imports,
  whitespace and a mutable default argument are fixed.

---

## [0.11.1] — 2026-10-25

### Changed
- **The diff report moved from `archilens.analyzers.diff` to `archilens.generators.diff_report`.**
  Analysis now only produces data, and turning it into Markdown and Mermaid is the generators' job.
  The AI review of PR #22 pointed out that the analyzers depended on the generators, and that PR #22
  had made that dependency stronger. A new rule in ArchiLens's own `.archilens.yml`,
  `analysis-without-rendering`, fails the build if it comes back.
  **If you import it in Python:** `from archilens.generators.diff_report import format_diff_as_markdown`.
  The report itself, the CLI and the GitHub Action are unchanged.

---

## [0.11.0] — 2026-10-25

### Added
- **AI review in the PR comment.** `archilens diff --ai`, and the GitHub Action with
  `enable-ai: "true"`, open the report with:
  - a few sentences on what the change does to the architecture;
  - up to four points worth a reviewer's attention;
  - a one-line description of each new module, in the change table;
  - the process flow of each entry-point file the change adds, as a collapsed sequence diagram.
  It costs one request, plus one per new entry point (at most two). The tables, rule results and
  `fail-on-violations` are unchanged and never use AI. Without credentials, or if the request fails,
  the report is the static diff with a warning in the log. Model-written text is sanitized: no HTML or
  images, no @-mentions, and it can't change the action's `violations-count`.
- Action input `ai-diagrams` (default `"false"`): with `enable-ai`, also adds AI to the uploaded
  diagrams. That costs about one request per module per run, so it is now a separate switch.

### Changed
- **`enable-ai: "true"` alone no longer adds AI to the uploaded diagrams**; add
  `ai-diagrams: "true"` for that. 0.10.0 workflows that set `enable-ai: "true"` now get the AI
  review in the comment instead.
- ArchiLens's own PR workflow runs the AI review.

---

## [0.10.0] — 2026-10-25

### Changed
- **The GitHub Action's `enable-ai` input now defaults to `"false"`.** AI only adds module summaries,
  process flows and patterns to the uploaded diagrams artifact. The PR comment and the rule checks never
  used it. With the old default, workflows without a key installed the Anthropic SDK and logged a
  "no credentials" warning on every run. AI is now an explicit opt-in: only the exact value `"true"`
  turns it on.
  **Upgrading:** if you pass `anthropic-api-key` and want the AI diagrams, add `enable-ai: "true"`.

---

## [0.9.1] — 2026-10-25

Fixes found by the first run of the AI features against the live Anthropic API.

### Fixed
- **Process flows now work without configuration.** Flows were only inferred for files listed under
  `analysis.entry_points`. That list is empty by default, so flows were silently skipped. When it is
  unset, ArchiLens now detects up to 5 entry points from `pyproject.toml` console scripts,
  `package.json` `bin` / `main`, and conventional file names (`main.go`, `app.py`,
  `*Application.java`, ...), and logs which files it picked. With none found, it says how to
  configure them. On ArchiLens itself it picks the CLI, the MCP server and the viewer.
- `archilens init` no longer writes four example entry-point patterns that matched nothing in most
  repositories and switched the detection off. They are now commented out.
- AI summaries in the L1 diagram (Mermaid labels, D2 tooltips) are cut at a word boundary and end in
  "…", instead of mid-word.
- The flow prompt asks the model to use one name per participant, so a sequence diagram no longer shows
  the same caller twice ("AI Coding Agent" and "Agent"). It also mentions CLI and `main` entry points,
  not just HTTP handlers.
- `INDEX.md` now describes every diagram: the module summary for L2, and the flow description for L3.
  The Description column was always empty, and the Mermaid index was a duplicate of the shared one.

---

## [0.9.0] — 2026-10-25

### Added
- **The GitHub Action is ready for the Marketplace.** It now lives at the repository root, so workflows
  use `saurabh-oss/archilens@v0.9.0`, and it has the `author` and `branding` (icon and color) the
  Marketplace listing needs. `saurabh-oss/archilens/github_action@<version>` keeps working: that path
  holds an identical copy, and a test keeps the two files in sync. ArchiLens's own PR workflow now runs
  the root action, the same one Marketplace users get.

---

## [0.8.0] — 2026-10-25

### Changed
- **The AI libraries are now optional extras.** `pip install archilens` installs the static analysis,
  diagrams, diff, rules and history without any LLM SDK: **31 MB and 22 packages, down from 243 MB and
  80** (LiteLLM alone was 122 MB). For AI features, install `archilens[ai]` (Claude) or
  `archilens[litellm]` (other providers).
  **Upgrading with AI in use:** `pip install "archilens[ai]"`. Without it, `analyze` prints one warning
  naming the missing extra and runs the static analysis. The GitHub Action installs the SDK itself when
  `enable-ai` is on.
- Removed the unused `jinja2` dependency.

### Fixed
- `archilens serve-mcp` without the `mcp` extra, and `archilens serve` without the `viewer` extra,
  crashed with a traceback (the checked import wasn't the one that failed). Both now print which
  extra to install and exit 1.

---

## [0.7.0] — 2026-10-25

### Changed
- **`archilens history` runs the real analysis on every ref.** Each ref's source files are read from the
  git object database into a temporary directory and analysed like `archilens analyze` (module layout,
  import resolution). Previously it counted files as "nodes" and lines starting with `import` as
  "edges". The table now shows modules, LOC, classes and module dependencies.
- **Dependency changes over time**: the report lists which module dependencies appeared or
  disappeared at each ref, and `history` prints how many.
- **Default refs work.** Without `--refs`, `history` expands `evolution.baseline_refs` (globs like
  `tags/v*` match tags in version order), skips refs that don't exist, falls back to all semver tags,
  and appends HEAD when it is past the last ref. Previously the default (`main` and a literal
  `tags/v*`) failed on repositories without a `main` branch, and on repositories with one it analysed
  only that branch. `evolution.baseline_refs` now defaults to empty, meaning semver tags plus HEAD.

---

## [0.6.2] — 2026-10-25

### Fixed
Every diagram is now checked with the official renderers (mermaid-cli, D2, PlantUML), including a
fixture whose names contain quotes, braces, `#`, `;`, `<>` and non-ASCII characters. That found:
- **D2 module and component diagrams drew every connected shape twice.** Connections named shapes by
  bare key while the shapes sat inside capability or module containers, so D2 created detached
  duplicates. Connections now use the full path (`container.shape`).
- **D2 sequence diagrams didn't compile** when a step had data (`.->` and unquoted labels). Steps now
  use `->` with quoted labels; async steps are dashed and guarded steps are wrapped in a labelled
  group, as in the Mermaid and PlantUML output.
- **D2 failed on summaries containing `<...>`** (tooltips are parsed as Markdown); angle brackets
  become `‹ ›`. D2 class boxes are now plain rectangles (interfaces dashed) instead of code-styled
  `shape: class` boxes.
- **IDs with punctuation broke all three formats** (for example a project named `Shop (demo)`): IDs
  are now ASCII letters, digits and underscores only; sequence-diagram participants and Mermaid
  classes use position-based IDs, so distinct names can't collide.
- **Mermaid sequence diagrams**: `;` and `#` in step text ended the statement or started an entity
  and are now escaped; calls no longer open activation bars that were never closed, and async steps
  use Mermaid's open arrow (`-)`).
- **PlantUML**: multi-line descriptions broke out of comments, and quotes broke labels.
- **Output file names** could contain characters invalid on Windows (`<>:"`) or in Markdown links
  (`#`, `;`), and two modules with the same name overwrote each other's L2 file. Names are now
  portable slugs, made unique when they collide.

### Added
- `scripts/render_check.py` and a **"Diagrams render" CI job** that renders every level in every
  format with the official tools on each push and pull request.

---

## [0.6.1] — 2026-10-25

### Fixed
- **AI outlines could include one-line bodies.** A declaration with its body on the same line
  (`def f(): return x`, `class A: x = 1`, `func F() { return x }`) was sent to the model whole, despite
  the documented "signatures only". Outline lines are now cut at the end of the signature: for Python
  at the `:` that closes the header, for brace languages at the first `{`.

---

## [0.6.0] — 2026-10-25

### Added
- **Module summaries see the code's shape.** The prompt now includes a signature outline of the module's
  largest files (class, function and type declarations, no bodies, capped at about 6,000 characters),
  built for Python, JavaScript/TypeScript, Java and Go. Previously the model saw only the module name
  and class names.
- **AI answers are cached by content** (`~/.archilens/ai_cache.db`, `ai.cache: true` by default). Any
  change to the model, effort, schema or prompt (including the code in it) misses the cache; unchanged
  modules are not re-summarised, which cuts cost and keeps summaries stable between runs.
- **Capability suggestions are used**: for modules with no configured capability, the AI's suggestion is
  stored as `suggested_capability` and shown in `analyze` output and MCP `get_module_context`, and
  `find_capability_owner` matches against it. It is never assigned, because capabilities drive CI rules.

### Fixed
- Process-flow inference always told the model the entry point was an `http_handler`; it now passes
  the `type` configured for the matching `analysis.entry_points` pattern.

---

## [0.5.0] — 2026-10-25

### Added
- **Change diagram in the diff report and PR comment.** A Mermaid diagram shows only the modules and
  module dependencies that changed: new, removed and resized modules, and new, removed or re-weighted
  dependencies (coloured, with import counts). A new dependency that breaks a `forbidden-dependency`
  rule is drawn thick red and labelled with the rule. Unchanged modules appear only as endpoints;
  above 30 modules or 40 dependencies the diagram is replaced by a one-line summary.

### Changed
- **`archilens diff` recognises moved files.** A class that only moved to another file (same name,
  unambiguous on both sides) is no longer reported as one removal plus one addition; each file move is
  a single `moved` entry listing its classes. Replaying the diff of PR #7 (which turned three modules
  into packages) shrinks the report from 53 to 36 entries.

---

## [0.4.1] — 2026-10-25

### Added
- **ArchiLens checks its own pull requests.** The repository's `.archilens.yml` now describes ArchiLens
  itself (capabilities and rules), and `.github/workflows/archilens.yml` runs the composite action on
  every PR against the code under review.
- Composite action input **`install`** (default `archilens`): what to `pip install`, so workflows can
  pin a release (`archilens==0.4.1`) or test a local checkout (`.`).

### Changed
- **ArchiLens's own dependency cycle is gone.** `config`, `engine` and `rules` are now packages
  (`archilens/config/`, …) instead of modules beside `cli.py`, so the top-level module only holds the
  CLI and nothing depends on it. Import paths are unchanged (`from archilens.config import …`).
  The repository's `no-cycles` rule is now `fail`, with a new rule that nothing imports the CLI.
- The MCP server reads the ArchiLens version for its cache key from package metadata.

### Fixed
- `archilens init` wrote a minimal stub when installed from PyPI, because the annotated example config
  wasn't part of the package. The example now ships as `archilens/templates/archilens.example.yml`,
  and `init` fills in the repository's name.

---

## [0.4.0] — 2026-10-24

### Added
- **Rule types.** Rules now declare `type: forbidden-dependency | no-cycles | max-fan-out`; the rule
  `name` is just a label. Rules named `no-layer-skip` or `max-fan-out` without a `type` keep working.
- **Capability rules**: `forbidden-dependency` can select either side by business capability
  (`from_capability` / `to_capability`) as well as, or instead of, by path glob.
- **`no-cycles` rule type**, reported once per cycle of modules.
- **Baseline for pull requests.** `archilens diff` evaluates rules on both refs; violations already on
  the base ref are listed as "existing" (folded in the PR comment) and don't fail the build. New
  `ci.fail_on: new | all` (default `new`).
- **`archilens check`** evaluates the rules on the working tree and exits 1 on a `fail` rule
  (`--json-output` for tooling).
- MCP `check_dependency_allowed` uses the same rules: capability rules, imports that would close a
  cycle, and imports that would exceed a fan-out limit.

### Changed
- **A rule that can never fire is now a configuration error**: an unknown or missing `type`, a
  `forbidden-dependency` without both sides, a `max-fan-out` without a positive `threshold`, or an
  `action` other than `warn` / `fail`. Previously such rules were silently ignored.
- **`archilens diff` fails only on new violations by default.** Set `ci.fail_on: all` for the previous
  behaviour. The GitHub Action's `fail-on-violations` and `violations-count` follow the same rule.
- Rules consider only module dependency edges; `max-fan-out` previously also counted class inheritance
  edges.

---

## [0.3.0] — 2026-10-24

### Added
- **Per-language import resolution.** Imports are resolved to files in the repository, then
  aggregated into module edges:
  - Python: absolute imports against the repository root, `src/` and the file's own source root,
    plus relative imports (`.x`, `..x`). Example folders such as `docs_src/` no longer shadow
    third-party packages of the same name.
  - JavaScript/TypeScript: relative paths with extension and `index` probing (including `.js`
    specifiers for `.ts` sources), `tsconfig.json`/`jsconfig.json` `baseUrl` and `paths` (comments,
    trailing commas and relative `extends` supported), and workspace packages by `package.json` name.
    Re-exports (`export … from`), `require()` in TypeScript and side-effect imports are now extracted.
  - Java: fully qualified, wildcard and static imports, via each file's `package` declaration.
  - Go: import paths under any `go.mod` module in the repository.
- **Layout-aware module grouping.** Modules are named relative to source roots (`src/`,
  `src/main/java`, `go.mod` directories, workspace packages) and single-child "trunk" directories are
  skipped, instead of always using the first two directories. Each JS/TS workspace package is one
  module. New `analysis.module_depth` setting (default 2).
- `e2e/` directories are treated as tests.

### Changed
- **Module IDs change for some layouts**: `src/`-layout Python, Maven/Gradle Java, JS/TS monorepos,
  and repositories whose code all sits under one top-level directory. Capability and rule patterns
  written as `dir/**` keep matching sub-modules of `dir`; patterns that name an old module exactly may
  need updating. Flat repositories with several top-level directories keep their module IDs.
- An edge's weight counts each (file, imported module) pair once; repeated mentions of the same import
  in a file (e.g. Go import blocks) were counted more than once.
- `archilens history` groups files into modules the same way as `analyze` and leaves out test files,
  so its module counts match.
- The MCP server maps a file to its module by longest directory prefix, matching discovery.

On the 7-repository benchmark (flask, fastapi, express, nest, spring-petclinic, gin, django), the five
repositories that had **no** dependency edges in 0.2.2 now have them: flask 0 → 9, express 0 → 26,
nest 0 → 172, spring-petclinic 0 → 4, gin 0 → 11. In a manual sample of 40 resolved cross-module
imports, every target was the correct file, and 3 of about 3,300 relative imports were unresolved (all
pointing at generated files not in the repository).

---

## [0.2.2] — 2026-10-24

### Changed
- **Default AI model is now `claude-opus-5-5`**, replacing the deprecated `claude-sonnet-4-20250514`.
  A new `ai.effort` setting (default `"low"`) controls reasoning effort on Claude 5-generation models;
  `claude-haiku-5-5` is documented as a cheaper option for summaries.
- **Claude 5-generation models use structured outputs** instead of a forced tool call, which
  `claude-opus-5-5` and `claude-sonnet-5-5` reject. Older models keep the forced tool call. Requests to
  `claude-opus-5-5`, `claude-opus-5`, `claude-fable-5-1` and `claude-sonnet-5-5` enable server-side
  refusal fallback. Requires `anthropic>=2.3`.
- **AI is skipped with a single warning when no Anthropic credentials are available**, or the model
  doesn't exist, instead of logging two warnings per module. Credentials are checked once up front
  with the Models API, which costs no tokens.
- **Files ignored by `.gitignore` are no longer analysed.** Inside a Git work tree, files come from
  `git ls-files`. The default excludes now also cover `.venv`, `site-packages`, `.tox`, `target`,
  `vendor`, `.next`, `coverage` and `*.min.js`. `archilens init` no longer writes an `exclude` list
  that replaced these defaults.
- **Files under `test/`, `tests/`, `__tests__/`, `spec/` and `testdata/` directories are treated as
  tests** at any depth, so a top-level `tests/` package no longer appears as the largest module.
- **The viewer binds to `127.0.0.1` by default**; `--host` changes it. `--debug` (the Werkzeug
  debugger) is refused unless the host is loopback.
- **The MCP server re-analyses when the repository changes**: a new commit, uncommitted edits,
  a `.archilens.yml` change or an ArchiLens upgrade. Previously a snapshot was reused for as long as
  HEAD stayed the same, including across ArchiLens upgrades.
- The `serve-mcp` setup hint now shows `claude mcp add` instead of a non-existent config path.
- The composite action writes the report to the job summary, and no longer fails when it can't
  comment on a fork PR.

### Fixed
- **Analysis is much faster**: each file is parsed once instead of three times, and
  Tree-sitter queries are compiled once per language. On nestjs/nest (1,521 TypeScript files) the
  dependency stage went from 44 s to 0.5 s.
- Cycle detection no longer enumerates every cycle, which could take exponential time on dense graphs.
- **Output is reproducible**: `INDEX.md` no longer embeds a timestamp (so the diagram workflow no
  longer commits on every push), paths are POSIX-style on every OS, and edges and diff entries are
  sorted.
- `archilens diff` reported new classes as "New module added"; entries now name the node type.
  Removing a class is `info`; removing a module stays a `warning`.
- AI summaries containing quotes, `<`, `>`, `|` or newlines broke Mermaid and D2 syntax; labels are
  now escaped.
- The viewer inserted module names, AI summaries and error messages into the page as raw HTML;
  they are now escaped.

### Docs
- README comparison table corrected against each competitor's current docs, with the date checked,
  plus a note on current language limitations.
- New sections for the MCP server and the composite action; rule types documented.
- Landing page claims about AI and Tree-sitter corrected.

---

## [0.2.1] — 2026-09-30

### Fixed
- **Capability mapping and CI rules now match the documented glob style.** A pattern
  such as `src/orders/**` matches the module `src/orders` itself; previously it matched
  nothing, so capabilities were never assigned and `no-layer-skip` rules never fired.
  Matching is now case-sensitive and separator-normalised on every OS. The same fix
  applies to the MCP `check_dependency_allowed` tool.
- **`archilens serve-mcp` works again on a fresh install.** The `mcp` extra is pinned to
  `<2`, because mcp 2.x removed `mcp.server.fastmcp`.
- **`serve-mcp --transport sse` no longer crashes** with a `TypeError` on startup.
- **MCP `get_module_context`** returned the parent module for files in a nested module
  (e.g. `pkg` instead of `pkg/sub`); the most specific module now wins.
- **`archilens diff` prints only the markdown report on stdout**, unwrapped. Logs and
  status messages from every command now go to stderr, so `archilens diff > diff.md`
  and `archilens analyze --json-output > snapshot.json` produce clean files, and the
  stdio MCP transport is no longer at risk from log lines on stdout.
- **GitHub Action**: finds and updates its previous PR comment instead of posting a new
  one on every push; `fail-on-violations` now fails the job when a rule with action
  `fail` is violated; the `diagrams-path`, `has-changes` and `violations-count` outputs
  are set; a failed diff is reported as an error instead of being posted as a comment.
- `archilens.__version__` reported `0.1.0`; the version is now defined once, in
  `archilens/__init__.py`.

### Changed
- `serve-mcp` has a new `--host` option for the SSE transport, defaulting to
  `127.0.0.1` (the previous code intended `0.0.0.0`).
- Workflows and the composite action use Node 24 releases of the GitHub actions
  (`checkout@v7`, `setup-python@v7`, `github-script@v9`, `upload-artifact@v7`,
  `download-artifact@v8`, `codecov-action@v7`).
- CI lint job is green: Ruff lint and format pass, and mypy strict passes with no errors.
  CI installs the `viewer` and `mcp` extras so both are tested and type-checked.
- README, landing page and CONTRIBUTING document installation from PyPI.

---

## [0.2.0] — 2026-06-10

### Added
- **MCP server** (`archilens serve-mcp`): exposes architecture knowledge to AI coding agents
  (Claude Code, Cursor, Copilot) via four tools: `get_module_context`,
  `check_dependency_allowed`, `find_capability_owner`, `get_architecture_context`.
  Supports stdio and SSE transports. Snapshot cache backed by SQLite at
  `~/.archilens/snapshots.db` — avoids re-analysis on repeated agent sessions.
- **Cytoscape.js interactive graph** for L1 module architecture. Handles 500+ nodes
  with compound capability groups, LOC-proportional node sizing, weighted edges,
  click-to-drill to L2, hover tooltips, and selectable layout algorithms.
  Mermaid retained for L2 class diagrams and L3 sequence diagrams.
- New `/api/graph/l1` endpoint returning Cytoscape-format JSON with capability parent
  nodes, module nodes, and weighted dependency edges.

### Changed
- **AI module**: all three analysis functions (`infer_process_flows`,
  `generate_module_summaries`, `detect_patterns`) now use Anthropic tool use
  (`tool_choice={"type":"tool"}`) for deterministic structured output — no more
  JSON fence-stripping. Non-Anthropic providers retain the text-parsing fallback.
- `generate_module_summaries` now runs up to 5 completions in parallel via
  `ThreadPoolExecutor` — ~12x faster on large repos.
- `ArchSnapshot.version` renamed to `project_type` to correctly store
  `monolith|library|service` instead of a version number.

### Fixed
- Diff engine now emits `modified` entries for real signals: node LOC changes >20%
  between refs, and edge weight (coupling) changes >20%.
  Previously `0 modified` was always reported despite the field existing.
- Hardcoded `your-org/archilens` link in diff markdown output replaced with correct URL.

---

## [0.1.0] — 2026-05-17

### Added
- Initial release
- Core static analysis pipeline (`archilens analyze`)
- L0–L3 Mermaid diagram generation
- AI-powered module summaries and process flow inference
- `archilens diff` for architecture drift detection
- `archilens serve` for interactive web viewer
- `archilens init` for config scaffolding
- GitHub Action composite workflow
- `.archilens.yml` configuration schema

[Unreleased]: https://github.com/saurabh-oss/archilens/compare/v0.19.1...HEAD
[0.19.1]: https://github.com/saurabh-oss/archilens/compare/v0.19.0...v0.19.1
[0.19.0]: https://github.com/saurabh-oss/archilens/compare/v0.18.3...v0.19.0
[0.18.3]: https://github.com/saurabh-oss/archilens/compare/v0.18.2...v0.18.3
[0.18.2]: https://github.com/saurabh-oss/archilens/compare/v0.18.1...v0.18.2
[0.18.1]: https://github.com/saurabh-oss/archilens/compare/v0.18.0...v0.18.1
[0.18.0]: https://github.com/saurabh-oss/archilens/compare/v0.17.0...v0.18.0
[0.17.0]: https://github.com/saurabh-oss/archilens/compare/v0.16.0...v0.17.0
[0.16.0]: https://github.com/saurabh-oss/archilens/compare/v0.15.1...v0.16.0
[0.15.1]: https://github.com/saurabh-oss/archilens/compare/v0.15.0...v0.15.1
[0.15.0]: https://github.com/saurabh-oss/archilens/compare/v0.14.0...v0.15.0
[0.14.0]: https://github.com/saurabh-oss/archilens/compare/v0.13.0...v0.14.0
[0.13.0]: https://github.com/saurabh-oss/archilens/compare/v0.12.0...v0.13.0
[0.12.0]: https://github.com/saurabh-oss/archilens/compare/v0.11.1...v0.12.0
[0.11.1]: https://github.com/saurabh-oss/archilens/compare/v0.11.0...v0.11.1
[0.11.0]: https://github.com/saurabh-oss/archilens/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/saurabh-oss/archilens/compare/v0.9.1...v0.10.0
[0.9.1]: https://github.com/saurabh-oss/archilens/compare/v0.9.0...v0.9.1
[0.9.0]: https://github.com/saurabh-oss/archilens/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/saurabh-oss/archilens/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/saurabh-oss/archilens/compare/v0.6.2...v0.7.0
[0.6.2]: https://github.com/saurabh-oss/archilens/compare/v0.6.1...v0.6.2
[0.6.1]: https://github.com/saurabh-oss/archilens/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/saurabh-oss/archilens/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/saurabh-oss/archilens/compare/v0.4.1...v0.5.0
[0.4.1]: https://github.com/saurabh-oss/archilens/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/saurabh-oss/archilens/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/saurabh-oss/archilens/compare/v0.2.2...v0.3.0
[0.2.2]: https://github.com/saurabh-oss/archilens/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/saurabh-oss/archilens/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/saurabh-oss/archilens/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/saurabh-oss/archilens/releases/tag/v0.1.0
