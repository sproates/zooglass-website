"""Build Folio with canonical URLs for its intended host."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from xml.etree import ElementTree as XML

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
PAGES = {
    "index.html": "Overview",
    "behaviours.html": "Behaviours",
    "architecture.html": "Architecture",
    "demonstrations.html": "Demonstrations",
    "integrations.html": "Integrations",
    "integrations-kafka.html": "Connect Kafka",
    "integrations-rabbitmq.html": "Connect RabbitMQ",
    "integrations-recovery.html": "Kafka recovery",
    "integrations-embedded.html": "Embed ZooGlass in Java",
    "verification.html": "Verification",
    "verification-timeline.html": "Deterministic timeline simulator",
    "verification-evidence.html": "Runtime evidence",
    "demonstrations-orders.html": "Orders",
    "demonstrations-sports.html": "Sports",
}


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


def asset(source, output):
    digest = sha256(source.read_bytes()).hexdigest()[:16]
    relative = Path("assets") / f"{source.stem}.{digest}{source.suffix}"
    copyfile(source, output / relative)
    return relative.as_posix()


def render(template, values):
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", value)
    return template


def build(output, base, documentation=None):
    if documentation and output.exists():
        raise ValueError("Documentation previews require a fresh output directory")
    (output / "assets").mkdir(parents=True, exist_ok=True)
    copyfile(SRC / "favicon.ico", output / "favicon.ico")
    media = SRC / "media"
    common = {
        "share_image": base + asset(SRC / "share.png", output),
        "favicon": asset(SRC / "favicon.svg", output),
        "touch_icon": asset(SRC / "apple-touch-icon.png", output),
        "css": asset(SRC / "folio.css", output),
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
    layout = (SRC / "layout.html").read_text()
    sitemap = XML.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for filename, name in PAGES.items():
        links = []
        for target, label in PAGES.items():
            if target.startswith(("demonstrations-", "verification-", "integrations-")):
                continue
            current = ' aria-current="page"' if target == filename or (target == "demonstrations.html" and filename.startswith("demonstrations-")) or (target == "verification.html" and filename.startswith("verification-")) or (target == "integrations.html" and filename.startswith("integrations-")) else ""
            href = "./" if target == "index.html" else target
            links.append(f'<a href="{href}"{current}>{label}</a>')
        if documentation:
            links.append('<a href="documentation/">Documentation</a>')
        canonical = base if filename == "index.html" else base + filename
        XML.SubElement(XML.SubElement(sitemap, "url"), "loc").text = canonical
        content = render((SRC / "pages" / filename).read_text(), common)
        site_identity = ""
        if filename == "index.html":
            identity = {"@context": "https://schema.org", "@type": "WebSite",
                        "name": "ZooGlass", "url": base}
            site_identity = '<script type="application/ld+json">' + json.dumps(identity).replace("<", "\\u003c") + '</script>'
        page = render(layout, dict(common, site_identity=site_identity, content=content, navigation="\n".join(links),
                                  description=DESCRIPTIONS[filename],
                                  title="ZooGlass · Event-driven live views" if filename == "index.html" else f"{name} · ZooGlass",
                                  canonical=canonical))
        (output / filename).write_text(page)
    if documentation:
        from documentation.render import build as build_documentation
        build_documentation(output, base, documentation)
    XML.indent(sitemap)
    XML.ElementTree(sitemap).write(output / "sitemap.xml", encoding="utf-8", xml_declaration=True)
    rule = "Allow: /" if base == "https://zooglass.io/" else "Disallow: /"
    (output / "robots.txt").write_text(f"User-agent: *\n{rule}\nSitemap: {base}sitemap.xml\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    parser.add_argument("--base", default="https://zooglass.io/")
    parser.add_argument("--documentation", type=Path, help="Pinned preview catalogue; does not publish")
    args = parser.parse_args()
    build(args.output, args.base.rstrip("/") + "/", args.documentation)
