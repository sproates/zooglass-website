# Documentation preview

This renderer adds numbered guides and locally hosted Javadoc to the existing
website. Guides use the same Folio page template, header, navigation, palette and
footer as the product pages. Javadoc receives the same header with isolated styles
and a matching Folio theme, while its generated API structure and scripts remain intact. It is opt-in: the ordinary product-site build is unchanged. It currently
keeps incomplete editions in preview mode unless an independently pinned release
activation is supplied. Activation adds publication labels, downloads and an explicitly
selected latest alias without rewriting the bundles. Current manuals and historical
guides have separate qualification records; rendering does not authorise deployment.

## Browser client

From 0.1.5 the service guide offers a browser client alongside the direct
WebSocket walkthrough. The edition must supply both archive hashes and a
browser chapter. The preview shows filenames and checksums. Activation adds
numbered GitHub links and the matching npm command. Switching from that chapter
to an earlier version opens its service guide or its embedded-only overview.

## Prepare and render

Install the pinned parser and its dependency once:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements-docs.txt
```

Obtain each `content.zip` export identified in `documentation-preview.json`
using the core repository's `docs/publishing/README.md`. Copy each to its listed
`.docs-cache/<version>.zip` path. These are prepared content,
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

Published 0.1.0–0.1.3 are embedded-only editions with retrospective, version-specific
setup and shared audited behaviour guides. Registration is documented only for
0.1.3. Original 0.1.1 and 0.1.2 Javadoc names an older dependency in its setup;
a presentation note points readers to the corrected edition guide without changing
the original archive. Historical API links can still lead to moving repository pages;
companion guides use pinned source references.

The unpublished 0.1.4 combined edition contains service and embedded manuals,
configuration-profile guidance and detailed runtime references. Original Javadoc
bytes and version-specific APIs remain independently pinned. All five editions
remain previews until publication admission and final approval.

## Rendering contract

- Markdown uses pinned CommonMark plus tables, with raw HTML disabled. Code stays
  escaped. Stable heading IDs support contents links and source anchors.
- Local guide links resolve through the explicit source/topic map. References to
  material outside the preview require an entry in `sourceReferences`; they use
  the exact guide-source commit and a visible external-reference marker. Missing
  references fail the build. No link silently targets current main or latest.
- Images and diagram extensions are not yet admitted; add their explicit rendering
  and asset contracts when manuals need them. The current bundles have neither.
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
publication acceptance of the manuals or permission to publish the website.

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

## Import a verified preview handoff

The core repository's `docs/publishing/handoff.py` exports the requested editions
from prepared, verified inputs. Transfer its completed directory and record the
printed SHA-256 separately. In a clean, committed website checkout, run:

```sh
.venv/bin/python -m documentation.import_handoff \
  --handoff /path/to/handoff --sha256 RECORDED_SHA256 \
  --output /path/to/new-preview --base http://10.0.0.6:8051/
```

Serve `new-preview/site`. The importer checks the complete handoff, creates the
pinned configuration, builds the site and validates local links before exposing
the output directory. Its `preview-receipt.json` records the input pin, website
commit, base URL and file hashes, including the renderer's deployment manifest.
The original Javadoc remains unchanged in the input bundle.

Repeat the same command to verify and reuse a completed preview. Changed inputs,
changed output files or a different website commit require a new output path.
A failed render leaves no completed output; retrying uses the same handoff.
A terminated process may leave a hidden temporary directory beside the output;
inspect and remove that directory after confirming the process has stopped.

This is a local preview receipt, not proof of deployment or release completion.
The command neither uploads files nor changes `latest`. Release assets, public
verification and live deployment remain separate release steps.

The local receipt detects accidental changes; it is not a signature. Resume
revalidates the retained inputs against the separately supplied handoff pin and
checks rendered provenance and file hashes. A coordinated rewrite of a rendered
page, deployment manifest and receipt is outside that consistency guarantee.
Live activation must use a separately retained output digest or a fresh verified
render; this preview importer does not perform activation.

## Render an approved release activation

Publication authority is separate from the immutable content bundle. The core
release tools produce a `documentation-release-activation` record only after
joining the public distributions and the reviewed full documentation handoff.
Its independently retained SHA-256 is an authority input, not a self-signature.
Keep the original handoff directory and all its sidecars unchanged.

Render the approved numbered site with the previous latest pointer preserved:

```sh
.venv/bin/python build.py --output /path/to/new-site --base https://zooglass.io/ \
  --documentation /path/to/catalogue.json \
  --activation /path/to/activation.json --activation-sha256 RETAINED_ACTIVATION_SHA256 \
  --handoff /path/to/original-handoff --stage numbered
```

The catalogue uses the existing preview input format and pins the same handoff
bundles. Its `latestComplete` remains `null`; the separately validated activation
record supplies publication state. Every retained edition must match its bundle,
product source, guide source/revision, original Javadoc and source references.
The historical embedded editions 0.1.0–0.1.3 retain their original publication
identities. The combined target uses the new activation. Earlier combined editions
require exact entries in `retainedPublications`, derived by the core producer from
an independently pinned previous activation. Their bundle and guide revision cannot
change silently. The first activation has `previousActivationSha256: null` and an
empty retained map; subsequent activations retain the previous pin and a bounded,
nonrecursive set of publication identities. The full-handoff reader-review hash is
retained alongside both public distribution reports.

The renderer checks its source files against `website.rendererCommit`. A later
commit containing only deployment controls can use those exact renderer bytes;
changing a renderer file requires a new reviewed renderer pin. The separate
hosting receipt records the actual deployment workflow and commit.

Activated pages have version-specific download links and omit the draft/upcoming
labels and added noindex metadata. The bundles still contain their original
candidate/preview metadata, and the hosted original Javadoc JARs are unchanged.
Preview builds without an activation retain their existing behaviour.

`--stage numbered` preserves `previous.websiteLatest`, including no latest alias
when it is `null`. Only the separately authorised `--stage latest` selects the
activation's target and writes `/documentation/latest/` as a redirect to that
numbered edition. When a latest edition exists, every version picker includes
`Latest (x.y.z)` linking to that alias. Topic and API version choices remain numbered. Rendering either stage
is a local preparation action: it does not deploy, change GitHub latest or prove
that any page is publicly available. The core coordinator gates the live sequence.

Activated builds validate local links and write two inventories:

- `documentation-deployment.json` format 2 records the activation hash, renderer
  commit, stage, selected latest, original content pins and rendered documentation.
- `site-deployment.json` format 1 records the same activation/stage/latest identity,
  base URL and hashes of **all** site files, excluding itself. Retain its hash
  independently and pin the complete deployment artifact separately.

Neither inventory claims completed hosting or atomic activation. Public HTTP
verification and the separately qualified hosting rollback procedure remain
required before release closeout. The original preview receipt is not deployment
approval and cannot substitute for the independent activation pin.
