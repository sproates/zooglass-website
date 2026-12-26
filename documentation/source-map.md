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
  render -->|shared shell| shell
  shell -->|one navigation template| header["src/header.html + src/site-header.css"]
  build -->|optional documentation input| render["documentation/render.py"]
  config["documentation-preview.json"] -->|independent bundle and product pins| bundle["documentation/bundles.py"]
  bundle -->|validated edition content| render
  render -->|edition navigation| presentation["documentation/presentation.py"]
  presentation -->|edition archive hashes and activated download links| client["Browser chapter"]
  render -->|source paths and stable topics| guides["documentation/guides.py"]
  render -->|original API pages and edition header| api["documentation/javadoc.py"]
  guides -->|escaped CommonMark and tables| parser["pinned markdown-it-py"]
  render -->|numbered routes and file hashes| output["preview + deployment manifest"]
  output -->|offline links, anchors and inventory| validate["documentation/validate.py"]
```

Dependencies are prepared separately. Rendering uses local pinned bundles only.
The activation overlay controls released labels and the selected latest route;
it does not deploy or change GitHub latest. Preview outputs retain format 1,
while activated documentation uses format 2 and a separately pinned full-site inventory.

```mermaid
flowchart TD
  authority["Pinned activation + original handoff"] -->|exact publication and edition joins| activation["documentation/activation.py"]
  activation -->|closed handoff validation| importer["documentation/import_handoff.py"]
  activation -->|renderer bytes at pinned commit| source["Git renderer revision"]
  render["documentation/render.py"] -->|validate publication overlay| activation
  render -->|release labels and versioned downloads| presentation["documentation/presentation.py"]
  build["build.py"] -->|numbered or latest stage| render
  build -->|check links before completion| validate["documentation/validate.py"]
  build -->|full inventory excluding itself| site["site-deployment.json"]
```
