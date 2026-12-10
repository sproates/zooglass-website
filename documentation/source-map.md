# Documentation renderer source map

The core repository owns technical content and immutable export provenance.
This repository owns presentation and the numbered website routes.

```mermaid
flowchart TD
  handoff["Pinned core handoff"] -->|verified closed inventory| importer["documentation/import_handoff.py"]
  importer -->|derived local configuration| bundle
  importer -->|fresh full-site preview| build
  importer -->|links and hashes before atomic completion| validate
  importer -->|input identity and output hashes| receipt["preview-receipt.json"]
  build["build.py"] -->|shared page shell| shell["site_layout.py + src/layout.html"]
  render -->|shared header, styles and footer| shell
  shell -->|one navigation template| header["src/header.html + src/site-header.css"]
  build -->|optional preview input| render["documentation/render.py"]
  config["documentation-preview.json"] -->|independent bundle and product pins| bundle["documentation/bundles.py"]
  bundle -->|validated edition content| render
  render -->|version menu, section navigation and chapter cards| presentation["documentation/presentation.py"]
  render -->|source paths and stable topics| guides["documentation/guides.py"]
  render -->|original API pages and edition header| api["documentation/javadoc.py"]
  guides -->|escaped CommonMark and tables| parser["pinned markdown-it-py"]
  render -->|numbered routes and file hashes| output["preview + deployment manifest"]
  output -->|offline links, anchors and inventory| validate["documentation/validate.py"]
```

Dependencies are prepared separately. Rendering uses local pinned bundles only.
