"""Build Folio with canonical URLs for its intended host."""
import argparse
import json
from pathlib import Path
from shutil import copyfile
from xml.etree import ElementTree as XML
from site_layout import PAGES, SiteLayout, asset, render

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"



DESCRIPTIONS = {
    "integrations-embedded.html": "Use ZooGlass embedded 0.1.0 in a Java 25 application. Add the Maven dependency, publish events and read maintained views with memory or local SQLite storage.",
    "integrations.html": "Connect Kafka and RabbitMQ to ZooGlass, or embed the Java library. Combine independent sources into maintained views with explicit recovery contracts.",
    "integrations-rabbitmq.html": "Connect RabbitMQ to ZooGlass: message mapping, durable receipts, acknowledgements and recovery, with a mixed Kafka orders and RabbitMQ payments example.",
    "integrations-kafka.html": "A practical path to connecting Kafka to ZooGlass, from the three-source example to your first partial and complete order views.",
    "integrations-recovery.html": "Understand Kafka adapter recovery: lost receipts, saved publication identity, checkpoints and explicit handling of held input.",
    "verification-timeline.html": "Understand Workbench deterministic timeline simulation, supported scenarios, repeatability guarantees and qualification evidence.",
    "verification-evidence.html": "Explore ZooGlass service, recovery, process crash and access-control evidence.",
    "demonstrations-orders.html": "Watch independent order, payment, stock and courier reports become configured ZooGlass views.",
    "demonstrations-sports.html": "Watch goal corrections and withdrawals produce different Sports views from one match feed.",
    "behaviours.html": "Configure late events, retries, source priority, freshness and corrected totals. Check and explain settings offline, and reuse explicit local templates.",
    "verification.html": "Workbench is a deterministic timeline simulator for ZooGlass. Control virtual time, test the real runtime and replay evidence alongside real-service and crash checks.",
    "index.html": "Maintain live views with ZooGlass as a service or embedded Java library. Verify runtime behaviour with Workbench, its deterministic timeline simulator.",
    "architecture.html": "See where ZooGlass fits between event sources and applications, how events contribute to fields, and how subscribers receive snapshots and updates.",
    "demonstrations.html": "Explore Fleet, Orders and Sports screen recordings: late reports, independent sources and corrected facts through ZooGlass.",
}


def build(output, base, documentation=None, *, activation=None, activation_sha256=None, handoff=None, stage=None):
    activation_inputs = (activation, activation_sha256, handoff, stage)
    if any(item is not None for item in activation_inputs) and (
            documentation is None or not all(item is not None for item in activation_inputs)):
        raise ValueError("Activation requires documentation, record, independent pin, original handoff and stage")
    if documentation and output.exists():
        raise ValueError("Documentation previews require a fresh output directory")
    (output / "assets").mkdir(parents=True, exist_ok=True)
    copyfile(SRC / "favicon.ico", output / "favicon.ico")
    media = SRC / "media"
    shell = SiteLayout(output, base)
    common = dict(shell.common) | {
        "video": asset(media / "continuous-driving.mp4", output),
        "poster": asset(media / "continuous-driving-desktop.webp", output),
        "footer": (SRC / "footer.html").read_text(),
    }
    for demo in ("orders", "sports"):
        common[demo + "_video"] = asset(media / (demo + ".mp4"), output)
        common[demo + "_poster"] = asset(media / (demo + ".webp"), output)
    common["demo_video_script"] = asset(SRC / "demo-video.js", output)
    for demo in ("fleet", "orders", "sports"):
        common[demo + "_phone_video"] = asset(media / (demo + "-mobile.mp4"), output)
        common[demo + "_phone_poster"] = asset(media / (demo + "-mobile.webp"), output)
    sitemap = XML.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for filename, name in PAGES.items():
        canonical = base if filename == "index.html" else base + filename
        XML.SubElement(XML.SubElement(sitemap, "url"), "loc").text = canonical
        content = render((SRC / "pages" / filename).read_text(), common)
        site_identity = ""
        if filename == "index.html":
            identity = {"@context": "https://schema.org", "@type": "WebSite",
                        "name": "ZooGlass", "url": base}
            site_identity = '<script type="application/ld+json">' + json.dumps(identity).replace("<", "\\u003c") + '</script>'
        page = shell.page("ZooGlass · Event-driven live views" if filename == "index.html" else f"{name} · ZooGlass",
                          DESCRIPTIONS[filename], '<main id="content">' + content + '</main>',
                          '/' if filename == 'index.html' else '/' + filename, filename,
                          documentation=bool(documentation), site_identity=site_identity)
        (output / filename).write_text(page)
    if documentation:
        from documentation.render import build as build_documentation
        deployment = build_documentation(output, base, documentation, activation=activation,
                                         activation_sha256=activation_sha256, handoff=handoff, stage=stage)
        if activation:
            for name in sorted(deployment['renderedFiles']):
                if name.endswith('/index.html') and not name.startswith('documentation/latest/'):
                    XML.SubElement(XML.SubElement(sitemap, 'url'), 'loc').text = base + name.removesuffix('index.html')
    XML.indent(sitemap)
    XML.ElementTree(sitemap).write(output / "sitemap.xml", encoding="utf-8", xml_declaration=True)
    rule = "Allow: /" if base == "https://zooglass.io/" else "Disallow: /"
    (output / "robots.txt").write_text(f"User-agent: *\n{rule}\nSitemap: {base}sitemap.xml\n")
    if activation:
        from documentation.activation import verify_renderer
        from documentation.import_handoff import encoded, inventory
        from documentation.validate import validate
        validate(output)
        verify_renderer(deployment['rendererCommit'])
        manifest = {'format': 1, 'baseUrl': base, 'rendererCommit': deployment['rendererCommit'],
                    'activationSha256': activation_sha256, 'stage': stage,
                    'latestComplete': deployment['latestComplete'], 'files': inventory(output)}
        (output / 'site-deployment.json').write_bytes(encoded(manifest))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    parser.add_argument("--base", default="https://zooglass.io/")
    parser.add_argument("--documentation", type=Path, help="Pinned preview catalogue; does not publish")
    parser.add_argument("--activation", type=Path, help="Independently approved release activation record")
    parser.add_argument("--activation-sha256", help="Separately retained activation SHA-256")
    parser.add_argument("--handoff", type=Path, help="Original verified documentation handoff")
    parser.add_argument("--stage", choices=('numbered', 'latest'))
    args = parser.parse_args()
    build(args.output, args.base.rstrip("/") + "/", args.documentation, activation=args.activation,
          activation_sha256=args.activation_sha256, handoff=args.handoff, stage=args.stage)
