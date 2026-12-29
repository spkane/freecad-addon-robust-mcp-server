# Author and publish the documentation

This guide covers the project’s MkDocs configuration, Markdown extensions,
generated API reference and versioned site. Start with
[development setup](contributing.md#development-setup) for dependencies.
Use the [release procedure](releasing.md) to publish a component.

## Choose a page and preview it

1. Find the page that owns the subject in the `nav` section of
   [mkdocs.yaml](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/mkdocs.yaml).
   Use `docs/getting-started/` for setup, `docs/guide/` for use,
   `docs/api/` for the Python reference and `docs/development/` for
   contributor and maintainer procedures. Keep the homepage in `docs/index.md`.
2. Open the page with a short statement of who needs it and what it covers.
   Link to the owning guide for prerequisites and related tasks. Check
   examples against current source, tool schemas and tests.
3. Add new pages to `nav`. Update incoming links when moving a page and map
   the old path under the `redirects` plugin's `redirect_maps` in
   `mkdocs.yaml`. Use paths relative to `docs/`. Test old URLs and deep
   links in the rendered site.
4. Preview locally and run the strict build from the repository root.

```bash
just documentation::serve
just documentation::build-strict
```

Stop the preview server before building in the same terminal.
`just documentation::build` writes a normal build to `site/`.
`just documentation::open` builds and opens the homepage where supported.
If configuration changes do not reload, restart the server. For more detail
use `uv run mkdocs build --strict -v`. The revision-date plugin reads Git
history, so a new, uncommitted file may lack revision information.

## Template variables

The macros plugin processes Markdown, including fenced code. This repository
uses custom delimiters so Python dictionary literals can appear in examples.
The following example shows both variable substitution and a conditional.

{%@ raw @%}

```markdown
Install `{{@ package_name @}}`.
{%@ if socket_port @%}
The socket bridge uses port {{@ socket_port @}}.
{%@ endif @%}
```

{%@ endraw @%}

Use `docs/variables.yaml` for shared values. It defines `project_name`,
`package_name`, `docker_image`, `repo_url`, `pypi_url`, `docker_url`,
`xmlrpc_port`, `socket_port` and example FreeCAD profile paths. For each of
`macos`, `linux` and `windows`, use the relevant `macro` or `mod` field,
such as `paths.macos.macro`. Check the active profile before relying on
an example location.

To display literal template syntax, place a raw block around the example.
Use the same block delimiters as the conditional above and the keywords
`raw` and `endraw`. The page context also exposes `page.url` and `now()`.
These expressions expand during the documentation build only. Keep files
that must render directly on GitHub free of template syntax.

## Markdown extensions

### Code and annotations

Use a language on each fenced block. Optional line numbers, highlighted
lines and numbered annotations work together. For inline highlighting use
a language prefix such as `#!python result.success`.

````markdown
```python linenums="1" hl_lines="2"
if result.success:  # (1)!
    return result.result
```

1. An empty collection can be a valid result.
````

### Alternatives and warnings

Use tabs when readers need one of several alternatives. Indent the contents
of each tab or admonition by four spaces.

```markdown
=== "Socket"

    Use the GUI workbench for interactive review.

=== "XML-RPC"

    Local review is unavailable in this mode.

!!! warning "Separate credentials"
    An HTTP key and a bridge pairing serve different connections.

??? note "More detail"
    This section starts collapsed.

???+ tip "Example"
    This section starts expanded.
```

Other supported admonition types include `abstract`, `info`, `success`,
`question`, `failure`, `danger`, `bug`, `example` and `quote`.

### Formatting and diagrams

| Purpose                                     | Source example                                                                |
| ------------------------------------------- | ----------------------------------------------------------------------------- |
| Shortcuts                                   | `++ctrl+c++`, `++cmd+shift+p++`                                               |
| Task markers                                | `- [ ] Pending`, `- [x] Complete`                                             |
| Highlight, subscript, superscript, deletion | `==text==`, `H~2~O`, `x^2^`, `~~text~~`                                       |
| Critic changes                              | `{++add++}`, `{--remove--}`, `{~~old~>new~~}`                                 |
| Critic emphasis and comments                | `{==highlight==}`, `{>>comment<<}`                                            |
| Footnotes                                   | `[^1]` in the text and `[^1]: Explanation` below                              |
| Definitions                                 | A term, a blank line and a definition beginning with a colon and three spaces |

Use standard Markdown tables for comparisons. A fenced `mermaid` block
renders a diagram. Check that labels remain readable in both color schemes.

````markdown
```mermaid
flowchart LR
    Client --> Server --> Bridge
```
````

### Links and images

Use relative Markdown paths with the `.md` suffix for internal links,
including anchors when useful. External links use the full URL. Place
screenshots in `docs/assets/images/`. Include descriptive alternative text.

```markdown
[Testing](contributing.md#testing)
![Local macro review](../assets/images/bridge-macro-review.png){ width="480" }
```

Use an attribute such as `{ align=right }` for alignment or
`{ .off-glb }` to exclude an image from GLightbox. For captions wrap the
image in `<figure markdown>` with a `<figcaption>` and closing `</figure>`.

## API documentation

The [Python API reference](../api/server.md) uses mkdocstrings to render
Google-style docstrings. Update the source docstrings when the API changes.
The following directive selects a module and overrides the heading level.

```markdown
::: freecad_mcp.server
    options:
      show_source: true
      heading_level: 3
```

Use `members` for a specific list of objects or `filters` for name patterns.
The global Python handler settings live in `mkdocs.yaml`.

## Site configuration

Material uses a dark slate palette by default, with a light option, deep
purple primary color and purple accent. The site provides navigation tabs,
sections, instant loading, a following table of contents and search with
suggestions, highlighting and shareable URLs. Builds include revision dates,
image zoom and HTML minification.

Put theme overrides under `docs/overrides/` and assets under `docs/assets/`.
Register styles and scripts in `extra_css` and `extra_javascript` in
`mkdocs.yaml`. For example, the homepage uses `assets/stylesheets/home.css`.

## Versioned documentation

The [documentation workflow](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/.github/workflows/docs.yaml)
uses mike to publish to `gh-pages`.

- Changes to `docs/**`, `mkdocs.yaml`, `src/**` or the documentation workflow
  on `main` update `latest` and set it as the default.
- A `robust-mcp-server-vX.Y.Z` tag creates a versioned snapshot. Workbench
  tags do not trigger this workflow. Server snapshots leave `latest` in place.
- Manual dispatch accepts a version (default `dev`) and a separate
  `set_latest` option. Check the target and default before using it.

Inspect local version history with `just documentation::list-versions` or
preview it with `just documentation::serve-versioned`. These read the local
`gh-pages` branch. For publication rehearsals use a disposable checkout.
The `deploy-dev`, `deploy-version VERSION` and `deploy-latest VERSION` recipes
in the documentation module change the local Git author configuration and
write to the local `gh-pages` branch. The last also changes the default.
`just documentation::delete-version VERSION` removes a local snapshot.

## References

See [MkDocs](https://www.mkdocs.org/), [Material](https://squidfunk.github.io/mkdocs-material/),
[PyMdown Extensions](https://facelessuser.github.io/pymdown-extensions/),
[mkdocstrings](https://mkdocstrings.github.io/) and
[mkdocs-macros-plugin](https://mkdocs-macros-plugin.readthedocs.io/).
