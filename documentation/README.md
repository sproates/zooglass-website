# Documentation preview

This renderer adds numbered guides and locally hosted Javadoc to the existing
website. Guides use the same Folio page template, header, navigation, palette and
footer as the product pages. Javadoc receives the same header with isolated styles
and a matching Folio theme, while its generated API structure and scripts remain intact. It is opt-in: the ordinary product-site build is unchanged. It currently
accepts incomplete preview editions only, with no latest-complete alias or release
promotion. Full manuals, historical audits and publication admission follow later.

## Prepare and render

Install the pinned parser and its dependency once:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements-docs.txt
```

Obtain the two `content.zip` exports identified in `documentation-preview.json`
using the core repository's `docs/publishing/README.md`. Copy them into
`.docs-cache/0.1.3.zip` and `.docs-cache/0.1.4.zip`. These are prepared content,
not service builds. The hashes in the preview catalogue are required; another
export needs an explicit reviewed pin update. Bundles stay outside Git history.

Render offline into a **new** output directory:

```sh
.venv/bin/python build.py --output preview \
  --base http://localhost:8051/ --documentation documentation-preview.json
.venv/bin/python -m documentation.validate preview
```

Use a threaded static server for preview so parallel Javadoc stylesheet and script
requests are served together. All documentation HTML has `noindex` metadata;
non-production builds also disallow crawling in robots.txt. The build does not
publish, fetch dependencies, rebuild Java or advance any latest pointer.

The version picker uses a bounded, scrollable menu of ordinary HTML links. Profile
landing pages show one title and clear chapter cards. Release provenance stays in
the deployment manifest rather than the reading interface. API theme overrides
load after generated styles and preserve search, links and member anchors.

The 0.1.3 embedded and unpublished 0.1.4 combined editions are **seed previews**.
The historical 0.1.3 seed retains a recipe targeting 0.1.0 and is labelled accordingly.
The 0.1.4 embedded manual replaces that recipe with a candidate-specific walkthrough,
lifecycle, subscriptions, controls and an HTTP snapshot application. Its shared
configuration reference now includes an explicit service/embedded/HA profile guide.
The historical seed still needs that applicability audit.
Original Javadoc bytes and version-specific APIs remain independently pinned.
The earlier 0.1.0–0.1.2 guides are explicitly not prepared.

## Rendering contract

- Markdown uses pinned CommonMark plus tables, with raw HTML disabled. Code stays
  escaped. Stable heading IDs support contents links and source anchors.
- Local guide links resolve through the explicit source/topic map. References to
  material outside the preview require an entry in `sourceReferences`; they use
  the exact guide-source commit and a visible external-reference marker. Missing
  references fail the build. No link silently targets current main or latest.
- Images and diagram extensions are not yet admitted; add their explicit rendering
  and asset contracts when manuals need them. The current seed bundle has neither.
- Version switching uses ordinary HTML links. A missing topic has a numbered
  notice page and a link to the selected edition, including with JavaScript off.
- Edition-scoped guide search filters the current edition’s content and labels
  results by profile/version. With JavaScript disabled, the full topic list remains
  navigable. API search uses the original generated Javadoc index.
- Javadoc keeps its generated links, scripts, search and member anchors. A parsed
  head/body insertion adds the version picker and Service/Embedded/API navigation without
  reserialising the original document. Original Javadoc is retained separately.
- The deployment manifest records content pins, catalogue hash, renderer source
  and dependency identities, presentation transform and rendered-file hashes.
  Adding an edition changes old navigation, not old content or original API bytes.
- Validation checks the exact generated documentation inventory and all local HTML
  links, resource paths and member anchors, including the existing product pages.

Run the fast, offline fixtures with `.venv/bin/python -m unittest discover -s tests`.
Real-bundle browser checks are additional qualification, including API search,
version/profile links, missing topics and phone-width layouts. A preview is not
acceptance of the seed manuals or permission to publish the website.

For the browser qualification, use an already prepared Playwright installation
and running preview (the test never installs browsers):

```sh
PLAYWRIGHT_MODULE=/absolute/path/to/node_modules/playwright \
  PREVIEW_URL=http://localhost:8051 node tests/browser-preview.cjs
```

The current real-bundle check covers API search and a registration member anchor,
return-to-guide navigation, edition-scoped guide filtering, 390-pixel layouts,
keyboard focus and missing-topic switching with JavaScript disabled.

On narrow screens, the labelled API tools control expands navigation and contents
in the page flow, above the reference text. Escape closes it. The documentation
subheader includes a direct link to Documentation home on guides and API pages.

Editions with more than eight chapters use a collapsible, height-bounded chapter
menu. It uses native details/links and works without JavaScript. Detailed runtime,
storage, policy and HA guides stay within the numbered edition; design/source and
qualification references remain explicit links to the pinned Git commit.
