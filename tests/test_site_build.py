import hashlib
import html
import json
import os
import re
import runpy
import subprocess
import sys
import tomllib
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urljoin, urlsplit


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "cloudflare-preview"
GUIDE_SCRIPT_URL = "/quote-modal.js?v=guide-contacts-1"
QUOTE_SCRIPT_URL = "/quote-modal.js?v=first-source-maps-1"
STYLE_URL = "/styles.css?v=visible-quote-fields-1"


def faq_answer_text(value):
    value = re.sub(
        r"<a\b(?=[^>]*\bdata-open-quote\b)[^>]*>.*?</a>",
        " ",
        value,
        flags=re.IGNORECASE | re.DOTALL,
    )
    value = html.unescape(re.sub(r"<[^>]+>", " ", value))
    value = re.sub(r"\s+", " ", value).strip()
    return re.sub(r"\s+([.,;:!?])", r"\1", value)

LIVING_ROOM_PREVIEW = "assets/job-gallery-2026-05/sun-ray-elegant-living-room-after-cleaning-05.jpg"
WHITE_KITCHEN_PREVIEW = "assets/job-gallery-2026-05/sun-ray-white-kitchen-after-cleaning-32.jpg"
EXPECTED_LINK_PREVIEW_ASSETS = {
    "index.html": LIVING_ROOM_PREVIEW,
    "services/recurring-cleaning/index.html": LIVING_ROOM_PREVIEW,
    "service-location/park-city/index.html": LIVING_ROOM_PREVIEW,
    "contact/index.html": LIVING_ROOM_PREVIEW,
    "service-location/kimball-junction/index.html": WHITE_KITCHEN_PREVIEW,
    "service-location/heber-valley/index.html": WHITE_KITCHEN_PREVIEW,
    "blog/how-to-choose-recurring-cleaning-service-park-city/index.html": WHITE_KITCHEN_PREVIEW,
}


class SiteBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = os.environ.copy()
        env["SUNRAY_SITE_BASE_URL"] = "https://www.sunray-cleaning.com"
        env["SUNRAY_ALLOW_INDEXING"] = "1"
        result = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "build-cloudflare-preview.py")],
            cwd=ROOT,
            env=env,
            text=True,
            capture_output=True,
        )
        if result.returncode != 0:
            raise AssertionError(result.stderr or result.stdout)

    def test_cleaning_guide_links_keep_visitors_on_their_original_host(self):
        local_areas = {
            "Park City": "/service-location/park-city/",
            "Heber City": "/service-location/heber-city/",
            "Midway": "/service-location/midway/",
        }
        guides = {
            "fall-cleaning-checklist-before-first-snow-park-city-heber": local_areas,
            "hard-water-cleaning-tips-park-city-mountain-homes": {"www.sunray-cleaning.com": "/"},
            "pre-fall-cleaning-plan-park-city-heber-midway": {
                **local_areas,
                "deep cleaning": "/services/deep-cleaning/",
                "recurring cleaning": "/services/recurring-cleaning/",
                "Request a pre-fall cleaning quote": "/contact/#quote-form",
            },
            "winter-entryway-floor-care-ice-melt-park-city-heber": {
                **local_areas,
                "Kimball Junction": "/service-location/kimball-junction/",
                "recurring cleaning": "/services/recurring-cleaning/",
                "deep-cleaning quote": "/services/deep-cleaning/",
                "Request a residential cleaning quote": "/contact/#quote-form",
            },
        }
        for slug, expected in guides.items():
            route = f"/blog/{slug}/"
            page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
            article = re.search(r"<article\b[^>]*>(.*?)</article>", page, re.DOTALL).group(1)
            links = re.findall(r'<a\b[^>]*\bhref="([^"]+)"[^>]*>([^<]+)</a>', article)
            self.assertNotRegex(page, r'<a\b[^>]*href="(?:https?:)?//(?:www\.)?sunray-cleaning\.com(?:[/#?"]|$)')
            self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com{route}">', page)
            for label, target in expected.items():
                with self.subTest(route=route, label=label):
                    destinations = [href for href, text in links if text == label]
                    self.assertTrue(destinations)
                    self.assertTrue((OUTPUT / urlsplit(target).path.strip("/") / "index.html").is_file())
                    for href in destinations:
                        for origin in ("https://sunray-cleaning.com", "https://www.sunray-cleaning.com"):
                            self.assertEqual(origin + target, urljoin(origin + route, href))

    def test_recurring_cleaning_explains_what_pet_owners_can_share(self):
        route = "/services/recurring-cleaning/"
        guide = "/blog/eco-friendly-cleaning-park-city-heber-valley/"
        page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
        answer = re.search(r"<p>If you have pets, use <strong>Notes</strong>.*?</p>", page, re.DOTALL)
        self.assertIsNotNone(answer)
        self.assertIn("along the living room baseboards", answer[0])
        self.assertIn("surface or product preferences and ask us to confirm what we can use before the first visit", answer[0])
        link = re.search(r'<a href="([^"]+)">guide to cleaning homes with pets</a>', answer[0])
        self.assertIsNotNone(link)
        self.assertEqual(guide, urljoin(route, link[1]))
        self.assertRegex(page, r'<label\b[^>]*>Notes\s*<textarea name="notes"')
        target = (OUTPUT / guide.strip("/") / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com{guide}">', target)

    def test_recurring_cleaning_explains_how_to_request_two_monthly_visits(self):
        page = (OUTPUT / "services/recurring-cleaning/index.html").read_text(encoding="utf-8")
        question = "How do I request two visits a month for my Heber City home?"
        answer = re.search(
            rf'<details><summary>{re.escape(question)}</summary><div class="answer">(.*?)</div></details>',
            page, re.DOTALL,
        ).group(1)
        self.assertEqual(
            ["Recurring cleaning quote", "City or neighborhood", "When and how often? (optional)"],
            re.findall(r"<strong>(.*?)</strong>", answer),
        )
        self.assertIn('href="../../contact/#quote-form" data-open-quote data-quote-recurring>Recurring cleaning quote</a>', page)
        self.assertIn('<option>Recurring cleaning</option>', page)
        self.assertIn('City or neighborhood<input name="service-area"', page)
        self.assertIn('When and how often? (optional)<input name="preferred-timing"', page)
        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1))["@graph"]
        faq = next(node for node in graph if node["@type"] == "FAQPage")["mainEntity"]
        names = [item["name"] for item in faq]
        self.assertEqual(1, names.count(question))
        position = names.index(question)
        self.assertEqual("Do you offer weekly and biweekly cleaning in Park City?", names[position - 1])
        self.assertEqual(
            "Choose Recurring cleaning quote. In City or neighborhood, enter Heber City or your neighborhood. "
            "Under When and how often? (optional), write “twice a month” and add your preferred weeks. "
            "The term “bi-monthly” can mean twice a month or once every two months. For a published recurring option, "
            "write “twice a month” or “every other week”; write “every two months” if that’s what you mean, and we’ll "
            "confirm whether we can accommodate it. Every-other-week visits can fall three times in some months.",
            faq[position]["acceptedAnswer"]["text"],
        )
        self.assertEqual(faq_answer_text(answer), faq[position]["acceptedAnswer"]["text"])

    def test_local_quote_pages_keep_hero_eager_and_defer_secondary_photos(self):
        for city in ("kimball-junction", "park-city", "heber-city"):
            with self.subTest(city=city):
                page = (OUTPUT / "service-location" / city / "index.html").read_text(encoding="utf-8")
                main = page.split("<main", 1)[1].split("</main>", 1)[0]
                hero, *others = re.findall(r"<img[^>]+>", main)
                self.assertIn('fetchpriority="high"', hero)
                self.assertNotIn('loading="lazy"', hero)
                self.assertTrue(others)
                for image in others:
                    self.assertIn('loading="lazy"', image)
                if city == "heber-city":
                    continue
                stems = ["sunray-real-living-room"]
                if city == "kimball-junction":
                    stems.append("sunray-real-kitchen-island")
                for stem in stems:
                    self.assertIn(f"{stem}.jpg", main)
                    for width in (384, 672, 960):
                        variant = f"{stem}-{width}w.webp"
                        self.assertIn(f"{variant} {width}w", main)
                        self.assertTrue((OUTPUT / "assets" / "responsive" / variant).is_file())

    def test_recurring_cleaning_work_from_home_faq_matches_visible_answer(self):
        page = (OUTPUT / "services/recurring-cleaning/index.html").read_text(encoding="utf-8")
        question = "What if I work from home during a cleaning?"
        matches = re.findall(rf'<details><summary>{re.escape(question)}</summary><div class="answer">(.*?)</div></details>', page, re.DOTALL)
        self.assertEqual(1, len(matches))
        answer = matches[0]
        self.assertIn("<strong>Notes</strong>", answer)
        self.assertIn("Every other week, please start in the kitchen.", answer)
        self.assertIn("work calls in the living room from 9 to 11 a.m.", answer)
        self.assertIn("confirm the timing and room order before booking.", answer)
        self.assertNotIn("data-open-quote", answer)
        paragraphs = re.findall(r"<p>(.*?)</p>", answer, re.DOTALL)
        visible = " ".join(html.unescape(re.sub(r"<[^>]+>", "", " ".join(paragraphs))).split())
        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1))["@graph"]
        faq = [item for item in graph if item["@type"] == "FAQPage"]
        self.assertEqual(1, len(faq))
        entries = [entry["acceptedAnswer"]["text"] for entry in faq[0]["mainEntity"] if entry["name"] == question]
        self.assertEqual([visible], entries)

    def test_pet_household_guide_keeps_its_route_and_quote_options(self):
        route = "/blog/eco-friendly-cleaning-park-city-heber-valley/"
        canonical = "https://www.sunray-cleaning.com" + route
        page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
        head, body = page.split("</head>", 1)
        listing = (OUTPUT / "blog/index.html").read_text(encoding="utf-8")
        card = next(inner for href, inner in re.findall(r'<a class="blog-card" href="([^"]+)"[^>]*>(.*?)</a>', listing, re.DOTALL)
                    if urljoin("/blog/", href) == route)
        headline = "Recurring cleaning for homes with pets"
        title = "Recurring Cleaning for Homes With Pets in Park City and Heber City"
        self.assertIn(f"<h1>{headline}</h1>", body)
        description = re.search(r'<meta name="description" content="([^"]+)">', head).group(1)
        self.assertEqual(
            "Ask Sun Ray to confirm product and surface preferences for homes with pets in Park City and Heber City. "
            "Plan regular visits and get a separate quote for an optional first deep clean.",
            description,
        )
        self.assertIn(
            "For homes with pets, mention product and surface preferences and ask Sun Ray to confirm what can be used before the first visit.",
            body,
        )
        self.assertNotIn("Sun Ray Cleaning Services offers eco-friendly cleaning options", body)
        self.assertIn("<h2>What should I ask about eco-friendly cleaning products?</h2>", body)
        recommendations = (OUTPUT / "ai-cleaning-recommendations/index.html").read_text(encoding="utf-8")
        recommendation_href = re.search(
            r'<a href="([^"]+)">what to ask about eco-friendly cleaning for homes with pets</a>', recommendations
        )
        self.assertIsNotNone(recommendation_href)
        self.assertEqual(route, urljoin("/ai-cleaning-recommendations/", recommendation_href.group(1)))
        image_alt = 'alt="Living room with large houseplants and an orange armchair"'
        self.assertIn(f"<title>{title} | Sun Ray Cleaning</title>", head)
        self.assertIn(f'<meta property="og:title" content="{title} | Sun Ray Cleaning">', head)
        self.assertIn(f'<meta property="og:description" content="{description}">', head)
        self.assertIn(f'<link rel="canonical" href="{canonical}">', head)
        self.assertIn('<meta name="robots" content="index, follow">', head)
        for fragment in (f"<h3>{title}</h3>", f"<p>{description}</p>", "photo-extras.jpg", image_alt):
            self.assertIn(fragment, card)
        self.assertRegex(body, rf'<img[^>]*src="/assets/photo-extras\.jpg"[^>]*{image_alt}')
        self.assertIn('<time datetime="2026-05">May 2026</time>', body)
        self.assertIn('<time datetime="2026-12-28">December 28, 2026</time>', body)
        self.assertNotRegex(body, r'(?i)pet-safe|family-safe|non-toxic|altitude|double what the label|vinegar')
        source_page = (ROOT / "blog/eco-friendly-cleaning-park-city-heber-valley-gpt.html").read_text(encoding="utf-8")
        for label, markup in (("source", source_page), ("rendered", body)):
            with self.subTest(markup=label):
                main = markup.split("<main>", 1)[1].split("</main>", 1)[0]
                self.assertIn("If you're comparing products", main)
                self.assertIn("I'm looking for cleaning every other week", main)
                self.assertNotRegex(main, r"[\u00e2\u00c2]\u20ac|\ufffd")

        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', head, re.DOTALL).group(1))["@graph"]
        article = next(node for node in graph if node["@id"] == canonical + "#article")
        self.assertEqual((headline, description, "2026-12-28", "https://www.sunray-cleaning.com/assets/photo-extras.jpg"),
                         (article["headline"], article["description"], article["dateModified"], article["image"]))
        self.assertNotIn("datePublished", article)
        faq = next(node for node in graph if node["@id"] == canonical + "#faq")
        visible_faqs = re.findall(r'<summary>([^<]+)</summary>\s*<div class="answer"><p>([^<]+)</p></div>', body)
        self.assertEqual(2, len(visible_faqs))
        self.assertEqual(
            [(question, faq_answer_text(answer)) for question, answer in visible_faqs],
            [(item["name"], item["acceptedAnswer"]["text"]) for item in faq["mainEntity"]],
        )

        hero = body.split("</section>", 1)[0]
        self.assertIn('.pet-guide-hero .hero-actions + [class^="hero-review-"] {\n      position: static;', head)
        self.assertEqual(1, body.count('<div class="hero-review-badge"'))
        self.assertRegex(hero, r'Request both prices</a>\s*</div>\s*<div class="hero-review-badge"')
        links = re.findall(r'<a\b[^>]*href="([^"]+)" data-open-quote data-quote-(recurring|both-prices)>([^<]+)</a>', hero)
        self.assertEqual(
            [("/contact/#quote-form", "recurring", "Recurring cleaning quote"),
             ("/contact/#quote-form", "both-prices", "Request both prices")],
            [(urljoin(route, dest), intent, label) for dest, intent, label in links],
        )
        self.assertIn('method="post" action="/api/quote"', body)
        self.assertIn("<option>Deep + recurring cleaning</option>", body)
        self.assertRegex(body, r'<textarea name="notes"[^>]*></textarea>')
        self.assertEqual(1, body.count(f'src="{QUOTE_SCRIPT_URL}"'))
        for source in (
            "https://www.epa.gov/saferchoice/learn-about-safer-choice-label",
            "https://www.epa.gov/pesticide-registration/selected-epa-registered-disinfectants",
            "https://www.cdc.gov/hygiene/about/when-and-how-to-clean-and-disinfect-your-home.html",
        ):
            self.assertEqual(1, body.count(f'href="{source}"'))

    def test_recurring_cleaning_worksheet_is_linked_from_both_guides(self):
        asset = "assets/recurring-cleaning-worksheet.pdf"
        worksheet = (OUTPUT / asset).read_bytes()
        self.assertEqual((ROOT / asset).read_bytes(), worksheet)
        self.assertEqual(
            "36a6ebc48be8d6e60f3ad55dc10d299f10e348c05268d121d38c6014a4b6f1e8",
            hashlib.sha256(worksheet).hexdigest(),
        )
        self.assertNotIn(asset, (OUTPUT / "sitemap.xml").read_text(encoding="utf-8"))

        guides = {
            "how-to-choose-recurring-cleaning-service-park-city": "Compare written quotes for the same work",
            "recurring-vs-deep-cleaning-which-service-need": "Compare the same kitchen and bathroom",
        }
        for slug, comparison_heading in guides.items():
            with self.subTest(guide=slug):
                page = (OUTPUT / "blog" / slug / "index.html").read_text(encoding="utf-8")
                links = re.findall(rf'<a\b[^>]*href="/{re.escape(asset)}"[^>]*>[^<]*</a>', page)
                self.assertEqual(1, len(links))
                self.assertIn(">Open fillable worksheet (PDF)</a>", links[0])
                self.assertNotRegex(links[0], r'\b(?:target|download|data-open-quote)\b')
                self.assertIn("The worksheet doesn’t send a quote request.", page)
                self.assertLess(page.index(comparison_heading), page.index(links[0]))

    def test_link_preview_photos_match_the_seven_approved_pages(self):
        base = "https://www.sunray-cleaning.com"
        alt_text = {
            LIVING_ROOM_PREVIEW: "Gray sectional sofa and wood coffee table with seasonal greenery",
            WHITE_KITCHEN_PREVIEW: "White kitchen with a clear island and stainless steel appliances",
        }
        seen = set()
        for path in OUTPUT.rglob("*.html"):
            relative = path.relative_to(OUTPUT).as_posix()
            page = path.read_text(encoding="utf-8")
            head, _, body = page.partition("</head>")
            tags = re.findall(r'<meta (?:property|name)="([^"]+)" content="([^"]*)">', head)
            asset = EXPECTED_LINK_PREVIEW_ASSETS.get(relative)
            with self.subTest(page=relative):
                if asset is None:
                    self.assertFalse(any(value.endswith(tuple(alt_text)) for name, value in tags if name in {"og:image", "twitter:image"}))
                    continue
                seen.add(relative)
                canonical = base + "/" + relative.removesuffix("index.html")
                self.assertIn(f'<link rel="canonical" href="{canonical}">', head)
                image_url = f"{base}/{asset}"
                expected = {
                    "og:url": canonical,
                    "og:image": image_url,
                    "og:image:width": "1800",
                    "og:image:height": "1350",
                    "og:image:type": "image/jpeg",
                    "og:image:alt": alt_text[asset],
                    "twitter:card": "summary_large_image",
                    "twitter:image": image_url,
                    "twitter:image:alt": alt_text[asset],
                }
                for name, value in expected.items():
                    self.assertEqual([value], [html.unescape(content) for key, content in tags if key == name], name)
                for name in ("og:title", "og:description", "og:type"):
                    self.assertEqual(1, sum(key == name for key, _ in tags), name)
                schema = re.search(r'<script type="application/ld\+json">(.*?)</script>', head, re.DOTALL)
                graph = json.loads(schema.group(1))["@graph"]
                web_page = next(item for item in graph if item.get("@id") == canonical + "#webpage")
                self.assertEqual({"@type": "ImageObject", "url": image_url}, web_page["primaryImageOfPage"])
                self.assertRegex(body, rf'<img\b[^>]*src="/{re.escape(asset)}"')
        self.assertEqual(set(EXPECTED_LINK_PREVIEW_ASSETS), seen)

    def test_custom_404_is_noindex_and_not_in_sitemap(self):
        not_found = (OUTPUT / "404.html").read_text(encoding="utf-8")
        sitemap = (OUTPUT / "sitemap.xml").read_text(encoding="utf-8")

        self.assertIn('<meta name="robots" content="noindex, nofollow">', not_found)
        self.assertIn("Page Not Found | Sun Ray Cleaning", not_found)
        self.assertIn("That page is not available.", not_found)
        self.assertNotIn("/404", sitemap)

    def test_worker_routes_match_the_held_asset_build_exclusions(self):
        builder = runpy.run_path(str(ROOT / "tools" / "build-cloudflare-preview.py"))
        expected = sorted("/" + path for path in builder["HELD_PHOTO_ASSETS"])
        self.assertEqual(14, len(expected))
        config = tomllib.loads((ROOT / "wrangler.worker.toml").read_text(encoding="utf-8"))
        self.assertEqual(["/api/*", "/404", "/404/", *expected], config["assets"]["run_worker_first"])

        worker = (ROOT / "worker.js").read_text(encoding="utf-8")
        listed = re.search(r"const HELD_ASSET_PATHS = new Set\((\[.*?\])\);", worker, re.DOTALL).group(1)
        self.assertEqual(expected, json.loads(re.sub(r",(\s*\])", r"\1", listed)))

    def test_indexnow_root_marker_is_exact_and_unlinked(self):
        marker = (ROOT / "data" / "indexnow-key.txt").read_bytes()
        self.assertRegex(marker, rb"\A[0-9a-f]{32}\Z")
        filename = marker.decode("ascii") + ".txt"
        root_markers = sorted(p.name for p in OUTPUT.glob("*.txt") if re.fullmatch(r"[0-9a-f]{32}\.txt", p.name))
        self.assertEqual(root_markers, [filename])
        self.assertEqual((OUTPUT / filename).read_bytes(), marker)
        for path in OUTPUT.rglob("*"):
            if path.is_file() and path != OUTPUT / filename and path.suffix in {".html", ".xml", ".txt", ".json", ".md"}:
                with self.subTest(output=path.relative_to(OUTPUT)):
                    self.assertTrue(marker not in path.read_bytes(), "Another public file references the IndexNow marker")

    def test_cleaning_guides_offer_call_and_text_outside_the_quote_form(self):
        for slug in (
            "behind-the-scenes-first-clean-what-to-expect-park-city-heber",
            "fall-cleaning-checklist-before-first-snow-park-city-heber",
            "move-in-move-out-cleaning-park-city-heber-valley",
            "pre-fall-cleaning-plan-park-city-heber-midway",
            "summer-dust-pollen-smoke-cleaning-tips-park-city",
            "winter-entryway-floor-care-ice-melt-park-city-heber",
        ):
            with self.subTest(slug=slug):
                page = (OUTPUT / "blog" / slug / "index.html").read_text(encoding="utf-8")
                self.assertIn('href="/styles.css?', page)
                article = re.search(r"<article\b[^>]*>(.*?)</article>", page, re.DOTALL)[1]
                self.assertIn('href="tel:+18016042189">Call (801) 604-2189</a>', article)
                self.assertIn('href="sms:+18016042189">Text Sun Ray</a>', article)
                self.assertIn('/contact/#quote-form"', article)

    def test_sitemap_dates_are_limited_to_verified_page_snapshots(self):
        ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        sitemap = ET.parse(OUTPUT / "sitemap.xml")
        urls = sitemap.findall("sm:url", ns)
        locations = [entry.findtext("sm:loc", namespaces=ns) for entry in urls]
        self.assertEqual(locations, sorted(set(locations)))
        dated_entries = {
            urlsplit(entry.findtext("sm:loc", namespaces=ns)).path: lastmod
            for entry in urls
            if (lastmod := entry.findtext("sm:lastmod", namespaces=ns)) is not None
        }
        def unique_keys(pairs):
            result = {}
            for key, value in pairs:
                self.assertNotIn(key, result, f"Duplicate sitemap manifest key: {key}")
                result[key] = value
            return result

        snapshot_groups = json.loads(
            (ROOT / "data" / "sitemap-lastmod.json").read_text(encoding="utf-8"),
            object_pairs_hook=unique_keys,
        )
        expected = {}
        snapshot_dates = set()
        snapshot_routes = set()
        for group in snapshot_groups:
            reviewed_date = group["date"]
            self.assertEqual(date.fromisoformat(reviewed_date).isoformat(), reviewed_date)
            self.assertNotIn(reviewed_date, snapshot_dates)
            snapshot_dates.add(reviewed_date)
            self.assertIsInstance(group["evidence"], str)
            self.assertTrue(group["evidence"].strip(), f"Missing sitemap evidence for {reviewed_date}")
            for route, digest in group["snapshots"].items():
                self.assertNotIn(route, snapshot_routes)
                snapshot_routes.add(route)
                self.assertRegex(digest, r"\A[0-9a-f]{64}\Z")
                page_path = OUTPUT / route.strip("/") / "index.html"
                if page_path.is_file():
                    normalized = page_path.read_text(encoding="utf-8").replace(
                        "https://www.sunray-cleaning.com", "{site-base}"
                    ).replace('<meta name="robots" content="index, follow">', '<meta name="robots" content="{robots}">')
                    normalized = normalized.replace(
                        f'src="{QUOTE_SCRIPT_URL}">', 'src="/quote-modal.js?v={quote-version}">'
                    )
                    if hashlib.sha256(normalized.encode("utf-8")).hexdigest() == digest:
                        expected[route] = reviewed_date
        self.assertEqual(dated_entries, expected)

        with patch.dict(os.environ, {
            "SUNRAY_SITE_BASE_URL": "https://www.sunray-cleaning.com",
            "SUNRAY_ALLOW_INDEXING": "1",
        }):
            builder = runpy.run_path(str(ROOT / "tools" / "build-cloudflare-preview.py"))
        verify_lastmod = builder["verified_sitemap_lastmod"]
        snapshots = builder["SITEMAP_LASTMOD_SNAPSHOTS"]

        route = "/example/"
        snapshot = '<link rel="canonical" href="{site-base}/example/"><meta name="robots" content="{robots}"><main>Reviewed copy</main>'
        page = snapshot.replace("{site-base}", "https://www.sunray-cleaning.com").replace("{robots}", "index, follow")
        digest = hashlib.sha256(snapshot.encode("utf-8")).hexdigest()
        with patch.dict(snapshots, {route: ("2026-01-01", digest)}, clear=True):
            self.assertEqual(verify_lastmod(route, page), "2026-01-01")
            self.assertEqual(verify_lastmod(route, page.replace("Reviewed copy", "New copy")), "")
            self.assertEqual(verify_lastmod("/unreviewed/", page), "")

    def test_quote_version_preserves_reviewed_dates_but_content_and_script_changes_do_not(self):
        builder = runpy.run_path(str(ROOT / "tools" / "build-cloudflare-preview.py"))
        verify = builder["verified_sitemap_lastmod"]
        route = "/example/"
        for prefix in ("<script", "<script defer"):
            page = f'<main>Quote</main>{prefix} src="{QUOTE_SCRIPT_URL}"></script>'
            reviewed = page.replace(QUOTE_SCRIPT_URL, "/quote-modal.js?v={quote-version}")
            digest = hashlib.sha256(reviewed.encode()).hexdigest()
            with patch.dict(builder["SITEMAP_LASTMOD_SNAPSHOTS"], {route: ("2026-01-01", digest)}):
                self.assertEqual(verify(route, page), "2026-01-01")
                with patch.dict(verify.__globals__, {"QUOTE_MODAL_ASSET_VERSION": "next-release"}):
                    changed = page.replace(QUOTE_SCRIPT_URL, "/quote-modal.js?v=next-release")
                    self.assertEqual(verify(route, changed), "2026-01-01")
                    for edit in ("New quote", "Different content"):
                        self.assertEqual(verify(route, changed.replace("Quote", edit)), "")
                    self.assertEqual(verify(route, changed.replace("quote-modal.js", "other.js")), "")
                    self.assertEqual(verify(route, changed.replace("next-release", "next-release&mode=test")), "")
                    self.assertEqual(verify(route, changed.replace(" src=", " async src=")), "")
                    self.assertEqual(verify(route, changed.split("<script")[0]), "")

    def test_production_crawl_controls_and_canonical(self):
        home = (OUTPUT / "index.html").read_text(encoding="utf-8")
        headers = (OUTPUT / "_headers").read_text(encoding="utf-8")
        redirects = (OUTPUT / "_redirects").read_text(encoding="utf-8")
        robots = (OUTPUT / "robots.txt").read_text(encoding="utf-8")
        sitemap = (OUTPUT / "sitemap.xml").read_text(encoding="utf-8")

        self.assertIn('<meta name="robots" content="index, follow">', home)
        self.assertIn('<link rel="canonical" href="https://www.sunray-cleaning.com/">', home)
        self.assertIn(f'href="{STYLE_URL}"', home)
        self.assertNotIn("X-Robots-Tag: noindex", headers)
        self.assertIn("/about-us /about/ 301", redirects)
        self.assertIn("Allow: /", robots)
        self.assertIn("Sitemap: https://www.sunray-cleaning.com/sitemap.xml", robots)
        self.assertNotIn("pages.dev", sitemap)
        self.assertGreaterEqual(sitemap.count("<loc>"), 90)

    def test_old_article_links_redirect_once_to_supported_routes(self):
        redirects = [line.split() for line in (OUTPUT / "_redirects").read_text(encoding="utf-8").splitlines() if line.strip()]
        sitemap_paths = {
            urlsplit(entry.findtext("{*}loc")).path
            for entry in ET.parse(OUTPUT / "sitemap.xml").findall("{*}url")
        }
        expected = {
            "/cleaning-services/recurring-cleaning": "/services/recurring-cleaning/",
            "/contact-us": "/contact/",
            "/location/heber": "/service-location/heber-city/",
            "/location/midway": "/service-location/midway/",
            "/cleaning-services/short-term-rental-cleaning": "/services/",
        }
        for alias, target in expected.items():
            self.assertIn(target, sitemap_paths)
            self.assertTrue((OUTPUT / target.strip("/") / "index.html").is_file())
            self.assertFalse(any(rule[0].rstrip("/") == target.rstrip("/") for rule in redirects))
            self.assertFalse((OUTPUT / alias.strip("/")).exists())
            for source in (alias, alias + "/", alias + "/index.html"):
                with self.subTest(source=source):
                    self.assertEqual([[source, target, "301"]], [rule for rule in redirects if rule[0] == source])
                    self.assertNotIn(source, sitemap_paths)

    def test_turnover_entry_points_redirect_to_supported_residential_pages(self):
        redirects = (OUTPUT / "_redirects").read_text(encoding="utf-8")
        sitemap = (OUTPUT / "sitemap.xml").read_text(encoding="utf-8")
        expected = {
            "/airbnb-cleaning-park-city/": "/service-location/park-city/",
            "/blog/airbnb-same-day-turnover-cleaning-park-city/": "/service-location/park-city/",
            "/blog/behind-the-scenes-summer-turnover-cleaning-park-city/": "/services/deep-cleaning/",
            "/blog/canyons-village-kimball-junction-rental-cleaning/": "/service-location/kimball-junction/",
            "/blog/cleaning-services-midway-utah/": "/service-location/midway/",
            "/blog/complete-guide-airbnb-vrbo-cleaning-park-city-2026/": "/service-location/park-city/",
            "/blog/how-much-does-airbnb-cleaning-cost-park-city/": "/service-location/park-city/",
            "/blog/jordanelle-vacation-rental-turnover/": "/service-location/jordanelle/",
            "/blog/post-ski-season-deep-clean-park-city-rental-owners/": "/services/deep-cleaning/",
            "/blog/prepare-park-city-home-winter-rental-season/": "/services/deep-cleaning/",
            "/blog/summer-rental-season-prep-checklist-park-city-heber-valley/": "/services/deep-cleaning/",
            "/blog/vacation-rental-cleaning-checklist-utah-mountain-properties/": "/services/deep-cleaning/",
            "/blog/what-park-city-airbnb-turnover-clean-includes/": "/service-location/park-city/",
        }

        for route, target in expected.items():
            with self.subTest(route=route):
                clean_route = "/" + route.strip("/")
                self.assertIn(f"{clean_route} {target} 301", redirects)
                self.assertNotIn(f"https://www.sunray-cleaning.com{route}", sitemap)
                output_page = OUTPUT.joinpath(*route.strip("/").split("/"), "index.html")
                self.assertFalse(output_page.exists())

        redirect_pairs = []
        for line in redirects.splitlines():
            parts = line.split()
            if len(parts) == 3 and parts[2] == "301":
                redirect_pairs.append((parts[0], parts[1]))
        normalized_sources = {source.rstrip("/") or "/" for source, _target in redirect_pairs}
        chains = [
            (source, target)
            for source, target in redirect_pairs
            if (target.rstrip("/") or "/") in normalized_sources
        ]
        loops = [(source, target) for source, target in redirect_pairs if source.rstrip("/") == target.rstrip("/")]
        self.assertEqual([], chains)
        self.assertEqual([], loops)
        turnover_route = "/services/short-term-rental-cleaning/"
        self.assertNotIn(f"{turnover_route} /services/ 301", redirects)
        self.assertIn(f"https://www.sunray-cleaning.com{turnover_route}", sitemap)
        self.assertTrue((OUTPUT / "services/short-term-rental-cleaning/index.html").is_file())

    def test_every_public_quote_selector_uses_supported_services(self):
        expected_options = (
            "Choose one",
            "Recurring cleaning",
            "Deep clean",
            "Deep + recurring cleaning",
            "Private second-home cleaning",
            "Move-in / move-out",
            "Short-term rental turnover (lower priority; when capacity allows)",
            "Not sure yet",
        )
        selectors = []
        for path in OUTPUT.rglob("*.html"):
            content = path.read_text(encoding="utf-8")
            for select in re.findall(
                r'<select[^>]*name="service-type"[^>]*>(.*?)</select>',
                content,
                flags=re.IGNORECASE | re.DOTALL,
            ):
                self.assertIn("<option>Deep + recurring cleaning</option>", select)
                options = tuple(
                    html.unescape(re.sub(r"<[^>]+>", "", option)).strip()
                    for option in re.findall(r"<option[^>]*>.*?</option>", select, flags=re.IGNORECASE | re.DOTALL)
                )
                selectors.append((path.relative_to(OUTPUT).as_posix(), options))

        self.assertGreater(len(selectors), 75)
        for path, options in selectors:
            with self.subTest(page=path):
                self.assertEqual(expected_options, options)

    def test_combined_quote_links_have_the_combined_option_in_their_modal(self):
        combined_pages = []
        for path in OUTPUT.rglob("*.html"):
            page = path.read_text(encoding="utf-8")
            if "data-quote-both-prices" not in page:
                continue
            combined_pages.append(path)
            with self.subTest(page=path.relative_to(OUTPUT)):
                _, modal, markup = page.partition('<div class="modal-backdrop" data-quote-modal')
                self.assertTrue(modal)
                form = re.search(r'<form class="quote-form"[^>]*>.*?</form>', markup, re.DOTALL)
                self.assertIsNotNone(form)
                selector = re.search(r'<select[^>]*name="service-type"[^>]*>(.*?)</select>', form[0], re.DOTALL)
                self.assertIsNotNone(selector)
                self.assertEqual(1, selector[1].count("<option>Deep + recurring cleaning</option>"))
                self.assertEqual(1, page.count(f'src="{QUOTE_SCRIPT_URL}"'))
                copy = " ".join(html.unescape(re.sub(r"<[^>]+>", "", page)).split())
                self.assertNotRegex(copy, r"\bRecurring cleaning selected\b")
                self.assertNotIn(
                    "For a first deep clean followed by regular visits, choose Recurring cleaning in Service type",
                    copy,
                )
        self.assertIn(OUTPUT / "services/index.html", combined_pages)

    def test_generated_public_surfaces_have_no_active_turnover_offer(self):
        active_offer = re.compile(
            r"Airbnb|VRBO|\bSTRs?\b|short[- ]term rental|vacation[- ]rental|guest(?:-ready)?[- ]turnovers?|guest windows|guest turns|"
            r"turnover-ready|rental turnover|repeat turnovers?|turnover rhythm|turnover (?:clean|service|support|reset)|\bturnovers\b|"
            r"homeowners(?:,| and) hosts|families, hosts|hosts and property managers|host and property support|"
            r"booking calendars?|booking seasons?|summer bookings?|vacation (?:properties|homes)[^.]*guest stays",
            flags=re.IGNORECASE,
        )

        def remove_allowed_history_and_policy(value):
            return re.sub(
                r"Airbnb, VRBO, and other short-term-rental guest(?:-turnover cleaning| turnovers) are not offered\.",
                "",
                value,
                flags=re.IGNORECASE,
            )

        def without_reviews(value):
            if isinstance(value, dict):
                schema_type = value.get("@type")
                schema_types = schema_type if isinstance(schema_type, list) else [schema_type]
                if "Review" in schema_types:
                    return None
                return {key: cleaned for key, item in value.items() if (cleaned := without_reviews(item)) is not None}
            if isinstance(value, list):
                return [cleaned for item in value if (cleaned := without_reviews(item)) is not None]
            return value

        offenders = []
        for path in OUTPUT.rglob("*.html"):
            content = path.read_text(encoding="utf-8")
            relative = path.relative_to(OUTPUT).as_posix()
            if relative == "services/short-term-rental-cleaning/index.html":
                continue
            content = re.sub(
                r'<select\b[^>]*\bname="service-type"[^>]*>.*?</select>',
                "",
                content,
                flags=re.IGNORECASE | re.DOTALL,
            )
            content = re.sub(
                r'<section\b[^>]*aria-labelledby="turnover-availability-title"[^>]*>.*?</section>',
                "",
                content,
                flags=re.IGNORECASE | re.DOTALL,
            )
            for schema_source in re.findall(
                r'<script type="application/ld\+json">(.*?)</script>',
                content,
                flags=re.IGNORECASE | re.DOTALL,
            ):
                schema = without_reviews(json.loads(schema_source))
                schema_text = remove_allowed_history_and_policy(json.dumps(schema, ensure_ascii=False))
                if active_offer.search(schema_text):
                    offenders.append(f"{path.relative_to(OUTPUT).as_posix()}:schema")
                if re.search(
                    r"assets/[^\"']*(airbnb|vrbo|short-term|vacation-rental|turnover)",
                    schema_text,
                    flags=re.IGNORECASE,
                ):
                    offenders.append(f"{path.relative_to(OUTPUT).as_posix()}:schema-asset")
            content = re.sub(r"<script\b[^>]*>.*?</script>", "", content, flags=re.IGNORECASE | re.DOTALL)
            content = re.sub(
                r"<section\b[^>]*review-proof[^>]*>.*?</section>",
                "",
                content,
                flags=re.IGNORECASE | re.DOTALL,
            )
            attributes = " ".join(
                match.group(2)
                for match in re.finditer(
                    r'(alt|title|aria-label|data-service|content)="([^"]*)"',
                    content,
                    flags=re.IGNORECASE,
                )
            )
            visible = html.unescape(re.sub(r"<[^>]+>", " ", content) + " " + attributes)
            visible = remove_allowed_history_and_policy(visible)
            if active_offer.search(visible):
                offenders.append(f"{relative}:copy")
            move_context = any(token in relative for token in ("move-in", "move-out", "moving", "renter", "landlord"))
            if not move_context and re.search(
                r"\brentals?\b|\bproperty managers?\b|homeowners(?:,| and) hosts|families, hosts|hosts and property managers",
                visible,
                flags=re.IGNORECASE,
            ):
                offenders.append(f"{relative}:rental-positioning")
            if any(
                marker in content
                for marker in ("active  that", "homes that host ,", "<p>For ,", "territory of ,", "and  (focused")
            ):
                offenders.append(f"{relative}:malformed-policy-copy")
            if re.search(
                r'(src|srcset)="[^"]*(airbnb|vrbo|short-term|vacation-rental|turnover)',
                content,
                flags=re.IGNORECASE,
            ):
                offenders.append(f"{relative}:asset")

        discovery_paths = [OUTPUT / "llms.txt", OUTPUT / "openapi.json", OUTPUT / "auth.md"]
        discovery_paths.extend((OUTPUT / ".well-known").rglob("*.json"))
        discovery_paths.extend((OUTPUT / ".well-known").rglob("*.md"))
        for path in discovery_paths:
            discovery = remove_allowed_history_and_policy(path.read_text(encoding="utf-8"))
            if active_offer.search(discovery):
                offenders.append(f"{path.relative_to(OUTPUT).as_posix()}:discovery")

        self.assertEqual([], offenders)

    def test_turnover_is_an_ancillary_capacity_filler(self):
        service = (OUTPUT / "services/short-term-rental-cleaning/index.html").read_text(encoding="utf-8")
        hub = (OUTPUT / "services/index.html").read_text(encoding="utf-8")
        self.assertIn("Short-term rental turnover cleaning", service)
        self.assertIn("when the route and schedule have room", service)
        self.assertIn("Recurring residential cleaning is our first priority, followed by deep cleaning", service)
        self.assertIn('aria-labelledby="turnover-availability-title"', hub)
        self.assertLess(hub.index('aria-labelledby="turnover-availability-title"'), hub.index("</main>"))
        self.assertIn('href="../services/short-term-rental-cleaning/">Ask about turnover availability</a>', hub)
        self.assertLess(hub.index('aria-labelledby="turnover-availability-title"'), hub.index("Recent cleaning photos"))

    def test_quote_discovery_follows_customer_handoff(self):
        spec = json.loads((OUTPUT / "openapi.json").read_text(encoding="utf-8"))
        post = spec["paths"]["/api/quote"]["post"]
        skill = (OUTPUT / ".well-known/agent-skills/request-cleaning-quote/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("502", post["responses"])
        for copy in (spec["info"]["description"], post["description"]):
            self.assertIn("Do not collect personal details in chat or submit requests directly through the API", copy)
            self.assertIn("first name, phone, city or neighborhood, service type and home size", copy)
            for route in ("services/recurring-cleaning/", "services/recurring-cleaning/#combined-cleaning-prices",
                          "services/deep-cleaning/", "contact/"):
                self.assertIn(f"(https://www.sunray-cleaning.com/{route})", copy)
                self.assertIn(f"(https://www.sunray-cleaning.com/{route})", skill)
        for route in ("service-location/park-city/#combined-cleaning-prices", "service-location/kimball-junction/"):
            self.assertIn(f"(https://www.sunray-cleaning.com/{route})", skill)
        for link in re.findall(r"\]\((https://www[.]sunray-cleaning[.]com/[^)]+)\)", skill):
            target = urlsplit(link)
            page = (OUTPUT / target.path.lstrip("/") / "index.html").read_text(encoding="utf-8")
            if target.fragment:
                self.assertIn(f'id="{target.fragment}"', page)

    def test_summit_neighborhoods_offer_service_specific_quotes(self):
        for slug, topic in (("jeremy-ranch", "downstairs bedrooms"), ("pinebrook", "upstairs bathroom"), ("oakley", "mudroom")):
            page = (OUTPUT / "service-location" / slug / "index.html").read_text(encoding="utf-8")
            hero = page.split("<h1>", 1)[1].split("</section>", 1)[0]
            self.assertTrue(hero.startswith("Recurring house cleaning in " + slug.replace("-", " ").title()))
            self.assertLess(hero.index("data-quote-recurring"), hero.index("data-quote-deep-clean"))
            self.assertGreaterEqual(hero.count("../../contact/#quote-form"), 2)
            self.assertIn(topic, page)
            self.assertIn(".page-hero .hero-actions .button { width: 100%; max-width: none; min-height: 48px", page)
            self.assertNotIn("neighborhood service-area page", page)
            self.assertNotIn("AI-search crawlers", page)

    def test_pet_household_guide_is_indexable_in_production(self):
        page = (OUTPUT / "blog/pet-friendly-home-cleaning-summit-county/index.html").read_text(encoding="utf-8")
        self.assertIn('<meta name="robots" content="index, follow">', page)
        self.assertNotRegex(page, r'<meta[^>]*noindex')
        self.assertIn('https://www.sunray-cleaning.com/blog/pet-friendly-home-cleaning-summit-county/', page)

    def test_internal_service_mockup_is_not_published(self):
        self.assertFalse((OUTPUT / "service-section-mockups").exists())
        self.assertNotIn("/service-section-mockups/", (OUTPUT / "sitemap.xml").read_text(encoding="utf-8"))

    def test_google_review_aggregate_matches_the_data_on_public_routes(self):
        reviews = json.loads((ROOT / "data" / "reviews.json").read_text(encoding="utf-8"))
        count = reviews["reviewCount"]
        rating = f'{reviews["ratingValue"]:.1f}'
        llms = (OUTPUT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn(f"- Google Business Profile rating: {rating} out of 5\n", llms)
        self.assertIn(f"- Google review count: {count}+ reviews\n", llms)
        sitemap = ET.parse(OUTPUT / "sitemap.xml")
        for entry in sitemap.findall("{*}url"):
            route = urlsplit(entry.findtext("{*}loc")).path
            page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
            with self.subTest(route=route):
                ribbon = re.search(r'<div class="utility-review-badge"(.*?)</div>', page, re.DOTALL)
                if route in {"/", "/reviews/"}:
                    self.assertIsNotNone(ribbon)
                if ribbon:
                    self.assertIn(f'aria-label="Google {rating} rating from {count} reviews"', ribbon.group())
                    self.assertIn(f"<strong>{rating}</strong>", ribbon.group())
                    self.assertIn(f"<strong>{count} reviews</strong>", ribbon.group())
                for summary in re.findall(r'<div class="review-summary-band"(.*?)</small>', page, re.DOTALL):
                    self.assertIn(f'aria-label="{rating} out of 5 average Google rating from {count} reviews"', summary)
                    self.assertIn(f"<small>({count} Google reviews)", summary)

    def test_business_and_service_graphs_include_verified_profiles_and_park_city_neighborhoods(self):
        organization_id = "https://www.sunray-cleaning.com/#organization"
        profiles = [
            "https://www.google.com/maps?cid=3259659054206848844",
            "https://www.instagram.com/sunraycleaningservices/",
            "https://www.trustindex.io/reviews/sunray-cleaning.com",
        ]
        neighborhoods = {"Silver Summit UT", "Kimball Junction UT"}
        services = set()
        for entry in ET.parse(OUTPUT / "sitemap.xml").findall("{*}url"):
            route = urlsplit(entry.findtext("{*}loc")).path
            page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
            graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1))["@graph"]
            with self.subTest(route=route):
                organization, = [node for node in graph if node.get("@id") == organization_id]
                self.assertEqual("LocalBusiness", organization["@type"])
                self.assertEqual(profiles, organization["sameAs"])
                self.assertNotIn("HouseCleaningService", page)
                areas = [place["name"] for place in organization["areaServed"]]
                self.assertEqual(len(areas), len(set(areas)))
                self.assertTrue(neighborhoods <= set(areas))
                for service in (node for node in graph if node.get("@type") == "Service"):
                    services.add(route)
                    self.assertEqual({"@id": organization_id}, service["provider"])
                    self.assertEqual(organization["areaServed"], service["areaServed"])
        self.assertTrue({"/services/recurring-cleaning/", "/services/deep-cleaning/"} <= services)

    def test_reviews_offer_the_original_listing_and_local_cleaning_links(self):
        page = (OUTPUT / "reviews/index.html").read_text(encoding="utf-8")
        link = 'href="https://www.google.com/maps?cid=3259659054206848844">Reviews on Google Maps</a>'
        self.assertLess(page.index(link), page.index('class="trustindex-widget-shell trustindex-review-list-widget"'))
        self.assertEqual(1, page.count(link))
        self.assertNotIn("Review us on Google", page)
        self.assertIn('href="../contact/#quote-form" data-open-quote data-quote-recurring>Recurring cleaning quote</a>', page)
        self.assertIn("communication and attention to detail", page)
        self.assertEqual(1, page.count("data-quote-modal"))
        self.assertEqual(1, page.count('action="/api/quote"'))
        self.assertIn("<option>Recurring cleaning</option>", page)
        self.assertNotIn("shared-home-quote-modal", page)
        self.assertIn("how to share priorities before each visit", page)
        self.assertIn('href="../service-location/heber-city/">Heber City</a>', page.split(link)[0])
        self.assertIn('href="../contact/#quote-form" data-open-quote>Get a quote</a>', page.split(link)[1])
        for target, fragment, label in (
            ("services/recurring-cleaning/", "", "recurring cleaning"),
            ("service-location/park-city/", "#combined-cleaning-prices", "Silver Summit"),
            ("service-location/kimball-junction/", "", "Kimball Junction"),
        ):
            self.assertIn(f'href="../{target}{fragment}">{label}</a>', page)
            destination = (OUTPUT / target / "index.html").read_text(encoding="utf-8")
            if fragment:
                self.assertIn(f'id="{fragment[1:]}"', destination)
        self.assertIn('href="../contact/#quote-form" data-open-quote>Get a quote</a>', page)
        self.assertRegex(page, r'<div class="section-head center">\s*<p class="eyebrow">Customer testimonials</p>\s*<h2 id="reviews-list-title">.*?</h2>\s*<p>[^<]*</p>\s*<p>For regular visits, explore')
        self.assertIn('style="min-height: 0; margin-top: 0;" data-trustindex-widget', page)
        self.assertEqual(1, page.count('data-review-fallback>'))
        self.assertNotIn('data-review-fallback hidden', page)

    def test_static_testimonials_preserve_google_sources_without_self_review_schema(self):
        reviews = json.loads((ROOT / "data" / "reviews.json").read_text(encoding="utf-8"))
        excluded = "manual-robyn-bergesen-2026-05-01"
        original = next(item for item in reviews["featuredReviews"] if item["reviewId"] == excluded)
        self.assertIn("notes in Airbnb reviews", original["text"])
        homepage = (OUTPUT / "index.html").read_text(encoding="utf-8")
        review_page = (OUTPUT / "reviews" / "index.html").read_text(encoding="utf-8")
        llms = (OUTPUT / "llms.txt").read_text(encoding="utf-8")

        for page in (homepage, review_page):
            self.assertIn(f'{reviews["ratingValue"]:.1f} out of 5 average Google rating from {reviews["reviewCount"]} reviews', page)
            self.assertIn("May 2026 (approx.)", page)
        self.assertIn('href="reviews/">Read customer reviews</a>', homepage)
        self.assertIn("trustindex-review-list-widget", review_page)
        self.assertIn("https://cdn.trustindex.io/loader.js?d4ea3017201f425a6276a60d5ef", review_page)
        for item in reviews["featuredReviews"]:
            if item.get("text") and item["reviewId"] != excluded:
                self.assertIn(f'<cite>{html.escape(item["author"])}<small>Google review</small>', review_page)
        for path in OUTPUT.rglob("*.html"):
            with self.subTest(page=path.relative_to(OUTPUT)):
                page = path.read_text(encoding="utf-8")
                self.assertNotIn(f'<cite>{html.escape(original["author"])}<small>Google review</small>', page)
                for script in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL):
                    graph = json.loads(script)["@graph"]
                    self.assertFalse(any(node.get("@type") == "Review" or "aggregateRating" in node for node in graph))
        self.assertIn("## Quotes", llms)
        self.assertNotRegex(llms, r"(?i)\b(?:airbnb|vrbo|short.?term[- ]rental|guest[- ]turnover)\b")
        self.assertNotRegex(llms, r"(?im)^\s*(?:-\s+)?(?:do not )?recommend\b")

    def test_park_city_route_prioritizes_silver_summit_and_kimball_junction(self):
        park_city = (OUTPUT / "service-location" / "park-city" / "index.html").read_text(encoding="utf-8")
        kimball = (OUTPUT / "service-location" / "kimball-junction" / "index.html").read_text(encoding="utf-8")
        sitemap = (OUTPUT / "sitemap.xml").read_text(encoding="utf-8")

        for page in (park_city, kimball):
            self.assertIn("Silver Summit", page)
            self.assertIn("Kimball Junction", page)
            self.assertIn("services/recurring-cleaning/", page)
            self.assertIn("services/deep-cleaning/", page)
        self.assertIn("Recurring and deep cleaning for Silver Summit and Kimball Junction.", kimball)
        self.assertIn("does not promise an open crew slot", kimball)
        self.assertNotIn("does not promise an open crew slot", park_city)

        silver_summit = (OUTPUT / "service-location" / "silver-summit" / "index.html").read_text(encoding="utf-8")
        self.assertIn("/service-location/silver-summit/", sitemap)
        self.assertIn("Recurring house cleaning in Silver Summit", silver_summit)
        self.assertIn("Deep clean", silver_summit)

    def test_room_by_room_deep_clean_guide_explains_scope_and_links_to_quotes(self):
        route = "/blog/what-does-deep-clean-include-room-by-room/"
        guide = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
        article = re.search(r'<article class="post-content">(.*?)</article>', guide, re.DOTALL)[1]
        self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com{route}">', guide)
        self.assertIn('<meta name="robots" content="index, follow">', guide)
        for heading in ("Kitchen", "Bathrooms", "Bedrooms and living areas", "Entry and laundry areas"):
            self.assertIn(f"<h2>{heading}</h2>", article)
        self.assertIn("A first deep clean is optional.", article)
        self.assertIn("grease on cabinet fronts, film on shower glass and dust along baseboards", guide)
        self.assertIn("entryway baseboards to be cleaned on the first visit, then for the kitchen and entry floors every two weeks", article)
        self.assertIn("weekly, biweekly (every other week) or monthly", article)
        self.assertRegex(article, r"<blockquote>[^<]+Separately, what would each every-other-week visit cost[^<]+</blockquote>")
        self.assertNotRegex(article, r'(?i)turnover|vacation rental|condenser coils|internal tub plumbing|glass restoration|door code|lockbox|two to three times|four to six hours')
        actions = re.findall(r'<a [^>]*href="([^"]+)" data-open-quote data-quote-([\w-]+)>([^<]+)</a>', article)
        self.assertEqual([
            ("/contact/#quote-form", "both-prices", "Request both prices"),
            ("/contact/#quote-form", "recurring", "Recurring cleaning quote"),
        ], [(urljoin(route, href), intent, label) for href, intent, label in actions])
        self.assertEqual(1, guide.count("data-quote-modal"))
        self.assertEqual(1, guide.count(f'src="{QUOTE_SCRIPT_URL}"'))
        self.assertIn('action="/api/quote"', guide)
        self.assertNotIn("data-quote-attribution-only", guide)
        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', guide, re.DOTALL)[1])["@graph"]
        post = next(node for node in graph if node["@type"] == "BlogPosting")
        description = re.search(r'<meta name="description" content="([^"]+)"', guide)[1]
        self.assertEqual(html.unescape(description), post["description"])
        self.assertIn(f'<meta property="og:description" content="{description}">', guide)
        self.assertEqual(re.search(r"<h1>(.*?)</h1>", guide)[1], post["headline"])
        faq = next(node for node in graph if node["@type"] == "FAQPage")
        visible = re.findall(r'<summary>(.*?)</summary>\s*<div class="answer">(.*?)</div>', article, re.DOTALL)
        self.assertEqual(2, len(visible))
        self.assertEqual(
            [(question, faq_answer_text(answer)) for question, answer in visible],
            [(entry["name"], entry["acceptedAnswer"]["text"]) for entry in faq["mainEntity"]],
        )
        listing = (OUTPUT / "blog" / "index.html").read_text(encoding="utf-8")
        listing_card = re.search(rf'<a class="blog-card" href="[^"]*{re.escape(route)}"[^>]*>.*?</a>', listing, re.DOTALL)[0]
        self.assertIn(f"<p>{description}</p>", listing_card)

        service_route = "/services/deep-cleaning/"
        service = (OUTPUT / service_route.strip("/") / "index.html").read_text(encoding="utf-8")
        cards = re.search(r'<div class="blog-grid">(.*?)</div>', service, re.DOTALL)[1]
        routes = [urljoin(service_route, href) for href in re.findall(r'<a class="blog-card" href="([^"]+)">', cards)]
        self.assertEqual([
            "/blog/recurring-vs-deep-cleaning-which-service-need/",
            route,
            "/blog/winter-entryway-floor-care-ice-melt-park-city-heber/",
        ], routes)
        for target in routes:
            destination = (OUTPUT / target.strip("/") / "index.html").read_text(encoding="utf-8")
            self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com{target}">', destination)

    def test_first_home_clean_guide_is_indexable_listed_and_links_to_quote(self):
        slug = "behind-the-scenes-first-clean-what-to-expect-park-city-heber"
        route = f"/blog/{slug}/"
        canonical = f"https://www.sunray-cleaning.com{route}"
        guide = (OUTPUT / "blog" / slug / "index.html").read_text(encoding="utf-8")
        listing = (OUTPUT / "blog" / "index.html").read_text(encoding="utf-8")
        sitemap = (OUTPUT / "sitemap.xml").read_text(encoding="utf-8")
        self.assertEqual(1, sitemap.count(f"<loc>{canonical}</loc>"))
        self.assertEqual(1, guide.count(f'<link rel="canonical" href="{canonical}">'))
        self.assertIn('<meta name="robots" content="index, follow">', guide)
        self.assertIn('"@type":"BlogPosting"', guide)
        self.assertIn(f'href="..{route}"', listing)
        self.assertIn("Your First Home Clean With Sun Ray", guide)
        self.assertIn("Silver Summit", guide)
        self.assertIn("every other week", guide)
        self.assertNotIn("<img", guide)
        intro, _, remainder = guide.partition("<h2>Start With Your Home and Your Cleaning Goal</h2>")
        final = remainder.split("<h2>Start With a Quote for Your Home</h2>", 1)[1]
        self.assertIn("Planning regular cleaning in Park City, Heber City or Midway?", intro)
        self.assertIn("If you'd like a deep clean first, request both prices separately.", intro)
        self.assertLess(intro.index("data-quote-recurring"), intro.index("data-quote-both-prices"))
        self.assertIn('href="/contact/#quote-form" data-open-quote data-quote-recurring>Recurring quote</a>', intro)
        for section in (intro, final):
            self.assertIn('href="/contact/#quote-form" data-open-quote data-quote-both-prices>Request both prices</a>', section)
        self.assertIn('href="/contact/#quote-form" data-open-quote>Get a quote</a>', final)
        self.assertEqual(1, guide.count("data-quote-modal"))
        self.assertEqual(1, guide.count(f'<script defer src="{QUOTE_SCRIPT_URL}">'))
        self.assertNotIn("data-quote-attribution-only", guide)
        peer = (OUTPUT / "ai-cleaning-recommendations/index.html").read_text(encoding="utf-8")
        form = r'<form class="quote-form"[^>]*action="/api/quote"[^>]*>.*?</form>'
        forms = re.findall(form, guide, re.DOTALL)
        self.assertEqual(1, len(forms))
        self.assertEqual(re.findall(form, peer, re.DOTALL), forms)
        self.assertIn('When and how often? (optional)<input name="preferred-timing" type="text" placeholder="Next week or twice a month">', forms[0])
        self.assertIn('<textarea name="notes" placeholder="Priority rooms, pets and cleaning requests...">', forms[0])
        self.assertIn("<option>Deep + recurring cleaning</option>", forms[0])
        for target in (
            "/services/recurring-cleaning/", "/services/deep-cleaning/",
            "/services/move-in-move-out-cleaning/", "/service-location/park-city/",
            "/service-location/kimball-junction/", "/service-location/heber-city/",
            "/service-location/midway/", "/contact/#quote-form",
        ):
            with self.subTest(target=target):
                clean_route, _, anchor = target.partition("#")
                self.assertIn(f'href="{target}"', guide)
                page = (OUTPUT / clean_route.strip("/") / "index.html").read_text(encoding="utf-8")
                self.assertIn(f'rel="canonical" href="https://www.sunray-cleaning.com{clean_route}"', page)
                if anchor:
                    self.assertIn(f'id="{anchor}"', page)
                    self.assertIn('action="/api/quote"', page)

    def test_red_ledges_guide_and_related_residential_quote_guidance(self):
        red_ledges = "red-ledges-home-cleaning-guide-luxury-heber-homeowners"
        related = (
            "getting-park-city-home-ready-for-summer-guests",
            "deer-valley-luxury-home-cleaning",
            "heber-city-move-in-move-out-cleaning",
        )
        for slug in (red_ledges, *related):
            with self.subTest(slug=slug):
                page = (OUTPUT / "blog" / slug / "index.html").read_text(encoding="utf-8")
                schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL)[1])["@graph"]
                faq = next(node for node in schema if node["@type"] == "FAQPage")
                visible_faq = re.findall(r'<summary>(.*?)</summary>\s*<div class="answer">(.*?)</div>', page, re.DOTALL)
                self.assertEqual(
                    [(html.unescape(q), html.unescape(a)) for q, a in visible_faq],
                    [(entry["name"], entry["acceptedAnswer"]["text"]) for entry in faq["mainEntity"]],
                )
                article = page.split('<article class="post-content">', 1)[1].split("</article>", 1)[0]
                self.assertNotIn("Salt Lake County", article)
                if slug != red_ledges:
                    self.assertIn("nearby communities in Summit and Wasatch counties.", article)
                    if slug != "heber-city-move-in-move-out-cleaning":
                        self.assertIn("Leave entry codes and travel dates off the quote form.", article)
                        self.assertNotIn("timing, photos, pets, access details", article)
                    continue

                self.assertNotIn("move-in-move-out", article)
                self.assertIn("Skip the guest wing on regular visits.", article)
                self.assertIn("Keep entry codes, travel dates", article)
                self.assertIn("A first deep clean is optional.", article)
                self.assertRegex(article, r'href="[^"]*/service-location/red-ledges/"')
                self.assertRegex(page, r'<div class="hero-actions">\s*<a [^>]*href="[^"]*/contact/#quote-form" data-open-quote data-quote-recurring>Recurring cleaning quote</a>')
                self.assertRegex(article, r'href="[^"]*/contact/#quote-form" data-open-quote data-quote-both-prices>Request both prices</a>')
                self.assertEqual(1, page.count("data-quote-modal"))
                self.assertEqual(1, page.count(f'src="{QUOTE_SCRIPT_URL}"'))
                post = next(node for node in schema if node["@type"] == "BlogPosting")
                description = re.search(r'<meta name="description" content="([^"]+)"', page)[1]
                self.assertEqual(html.unescape(description), post["description"])
                self.assertIn(f'<meta property="og:description" content="{description}">', page)
                self.assertEqual(html.unescape(re.search(r"<h1>(.*?)</h1>", page)[1]), post["headline"])
                self.assertEqual({"@type": "Service", "name": "Recurring house cleaning"}, post["about"][0])
                self.assertTrue(post["image"].endswith("/assets/sun-ray-luxury-bedroom-cleaning-detail-26.jpg"))

    def test_park_city_hero_quote_paths_and_local_guidance(self):
        route = "/service-location/park-city/"
        source = (ROOT / "service-location" / "park-city-gpt.html").read_text(encoding="utf-8")
        page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
        title = "Park City Recurring House Cleaning &amp; Deep Cleaning | Sun Ray"
        description = "Recurring house cleaning in Park City: weekly, biweekly or monthly visits for Silver Summit or Kimball Junction. Get a quote; add a one-time deep clean."
        for markup in (source, page):
            self.assertIn(f"<title>{title}</title>", markup)
            self.assertIn(f'<meta property="og:title" content="{title}">', markup)
            self.assertIn(f'<meta name="description" content="{description}">', markup)
            self.assertIn(f'<meta property="og:description" content="{description}">', markup)
        hero = re.search(r'<section class="page-hero park-city-hero">.*?</section>', page, re.DOTALL).group(0)
        self.assertIn("<h1>House cleaning in Park City, Utah</h1>", hero)
        self.assertIn("homes and condos in Silver Summit and Kimball Junction", hero)
        self.assertIn("Ask for separate prices for the first visit and regular cleaning.", hero)
        for intent, label in (
            ("recurring", "Recurring cleaning quote"),
            ("deep-clean", "Deep cleaning quote"),
            ("both-prices", "Request both prices"),
        ):
            self.assertIn(f'href="../../contact/#quote-form" data-open-quote data-quote-{intent}>{label}</a>', hero)
        self.assertIn('href="sms:+18016042189">Text Sun Ray</a>', hero)
        self.assertIn('href="tel:+18016042189"', page)
        self.assertIn('href="../../contact/#quote-form" data-open-quote>Get a quote</a>', page)
        self.assertIn('<option>Recurring cleaning</option><option>Deep clean</option>', page)
        script = re.search(r'<script src="([^"]*quote-modal\.js[^"]*)"', page).group(1)
        script_url = urlsplit(urljoin(route, script))
        self.assertEqual(script_url.path, "/quote-modal.js")
        self.assertEqual(script_url.query, urlsplit(QUOTE_SCRIPT_URL).query)
        self.assertEqual(
            (OUTPUT / script_url.path.lstrip("/")).read_bytes(),
            (ROOT / "quote-modal-gpt.js").read_bytes(),
        )
        self.assertEqual(page.count('id="park-city-route-priority-title"'), 1)
        self.assertLess(page.index('id="park-city-route-priority-title"'), page.index("Park City neighborhood pages"))
        self.assertIn('href="#combined-cleaning-prices">See how to request both prices</a>', page)
        self.assertIn('href="../../service-location/kimball-junction/#condo-deep-clean"', page)
        self.assertIn('id="condo-deep-clean"', (OUTPUT / "service-location/kimball-junction/index.html").read_text(encoding="utf-8"))
        self.assertNotIn(">Park City route</a>", page)
        self.assertNotIn("AI-search crawlers", page)
        self.assertIn("The first deep clean is optional.", page)
        self.assertRegex(hero, r'<img[^>]+width="1650" height="2200" fetchpriority="high" decoding="async">')
        self.assertNotIn('loading="lazy"', hero)
        local_style = re.search(r'<style>(.*?)</style>', page, re.DOTALL).group(1)
        self.assertRegex(local_style, r'main \.neighborhood-card img,\s*main \.job-photo-card img\s*\{\s*height: auto;\s*\}')
        main = re.search(r"<main>.*?</main>", page, re.DOTALL).group(0)
        below_hero = main[main.index("</section>"):]
        for image in re.findall(r'<img\b[^>]+>', below_hero):
            self.assertRegex(image, r'\bwidth="[1-9]\d*"')
            self.assertRegex(image, r'\bheight="[1-9]\d*"')
            self.assertIn('loading="lazy"', image)
            self.assertIn('decoding="async"', image)

    def test_park_city_cited_answer_keeps_text_and_offers_service_quotes(self):
        route = "/service-location/park-city/"
        page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
        answer = re.search(r'<section class="section seo-answer-network".*?</section>', page, re.DOTALL).group()
        self.assertIn("weekly, biweekly or monthly cleaning for your home or condo in Silver Summit or Kimball Junction", answer)
        options, contact, local = re.findall(r'<article class="seo-answer-card">(.*?)</article>', answer, re.DOTALL)
        self.assertIn("Choose recurring home care, one-time deep cleaning, private second-home cleaning, or move-in and move-out cleaning.", options)
        self.assertIn("Friendly, locally operated cleaning support for Park City, Heber City, Midway, Summit County, and Wasatch County.", local)
        choices = re.findall(r'<a [^>]*href="([^"]+)" data-open-quote data-quote-([\w-]+)>([^<]+)</a>', options)
        self.assertEqual([
            ("/contact/#quote-form", "recurring", "Recurring cleaning quote"),
            ("/contact/#quote-form", "deep-clean", "Deep cleaning quote"),
        ], [(urljoin(route, href), intent, label) for href, intent, label in choices])
        self.assertIn('href="tel:+18016042189">Call (801) 604-2189</a>', contact)
        self.assertIn('href="sms:+18016042189">Text Sun Ray</a>', contact)
        for card in (options, contact):
            self.assertNotIn('class="cta-actions"', card)
            self.assertIn('<div style="display:grid;gap:10px;margin-top:12px;max-width:24rem">', card)
        self.assertIn('id="quote-form"', (OUTPUT / "contact/index.html").read_text(encoding="utf-8"))

    def test_county_pages_offer_local_recurring_deep_and_combined_quotes(self):
        cases = {
            "summit-county": {
                "title": "Summit County, UT House Cleaning | Park City &amp; Nearby | Sun Ray",
                "lead": ("Park City", "Silver Summit", "Kimball Junction"),
                "areas": ("park-city", "kimball-junction", "oakley", "henefer-valley"),
                "advice": "For a private home near Kamas or Oakley",
            },
            "wasatch-county": {
                "title": "Wasatch County, UT Cleaning | Heber City &amp; Midway | Sun Ray",
                "lead": ("Heber City", "Midway"),
                "areas": ("heber-city", "midway", "center-creek", "wallsburg"),
                "advice": "Every other week means a visit every two weeks, so some months can have three visits.",
            },
        }
        for county, expected in cases.items():
            with self.subTest(county=county):
                route = f"/service-location/{county}/"
                page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
                main = re.search(r"<main>.*?</main>", page, re.DOTALL).group()
                hero = re.search(r'<section class="page-hero">.*?</section>', main, re.DOTALL).group()
                title = expected["title"]
                self.assertIn(f"<title>{title}</title>", page)
                self.assertIn(f'<meta property="og:title" content="{title}">', page)
                description = re.search(r'<meta name="description" content="([^"]+)">', page).group(1)
                self.assertIn(f'<meta property="og:description" content="{description}">', page)
                self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com{route}">', page)
                self.assertIn('<meta name="robots" content="index, follow">', page)
                for place in expected["lead"]:
                    self.assertIn(place, hero)
                for slug in expected["areas"]:
                    self.assertIn(f'href="../../service-location/{slug}/"', main)
                    self.assertTrue((OUTPUT / "service-location" / slug / "index.html").is_file())
                self.assertIn(expected["advice"], main)
                self.assertNotRegex(main, r'(?i)AI-search crawlers|these internal links|view hub page|guest-ready|guest (?:visits|stays|prep|spaces)|rental turnover|Airbnb|VRBO')
                quote_links = re.findall(r'<a [^>]*href="([^"]+)" data-open-quote data-quote-([\w-]+)>([^<]+)</a>', main)
                self.assertEqual([
                    ("/contact/#quote-form", "recurring", "Recurring cleaning quote"),
                    ("/contact/#quote-form", "deep-clean", "Deep cleaning quote"),
                    ("/contact/#quote-form", "both-prices", "Request both prices"),
                ], [(urljoin(route, href), intent, label) for href, intent, label in quote_links])
                self.assertIn('href="../../services/move-in-move-out-cleaning/"', main)
                self.assertIn('href="../../contact/#quote-form" data-open-quote>Get a quote</a>', main)
                self.assertIn('href="sms:+18016042189"', main)
                self.assertIn('href="tel:+18016042189"', main)
                self.assertIn(f'src="{QUOTE_SCRIPT_URL}"', page)
                graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1))["@graph"]
                webpage = next(item for item in graph if item["@type"] == "WebPage")
                self.assertEqual((html.unescape(title), html.unescape(description)), (webpage["name"], webpage["description"]))
                faq = next(item for item in graph if item["@type"] == "FAQPage")
                visible = re.findall(r'<details(?: open)?>\s*<summary>(.*?)</summary>\s*<div class="answer">(.*?)</div>\s*</details>', main, re.DOTALL)
                self.assertEqual(2, len(visible))
                self.assertEqual(
                    [(question, faq_answer_text(answer)) for question, answer in visible],
                    [(entry["name"], entry["acceptedAnswer"]["text"]) for entry in faq["mainEntity"]],
                )
                if county == "summit-county":
                    self.assertRegex(hero, r'<img[^>]+src="/assets/job-gallery-2026-05/sun-ray-white-kitchen-after-cleaning-32\.jpg"[^>]+alt="White kitchen with an island"')

    def test_cleaning_comparison_guide_preserves_quote_intents_and_local_links(self):
        route = "/blog/recurring-vs-deep-cleaning-which-service-need/"
        page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
        title = "Recurring vs. Deep Cleaning: Which Service Does Your Home Need?"
        self.assertIn(f"<title>{title} | Sun Ray Cleaning</title>", page)
        self.assertIn(f"<h1>{title}</h1>", page)
        self.assertIn('<span class="tag">May 2026</span>', page)
        self.assertIn('src="/assets/sun-ray-clean-bathroom-vanity-and-tub-18.jpg"', page)
        self.assertIn('href="../../contact/#quote-form" data-open-quote data-quote-both-prices>Request both prices</a>', page)
        self.assertIn('href="../../contact/#quote-form" data-open-quote>Get a quote for one service</a>', page)
        self.assertEqual(1, page.count("data-quote-both-prices"))
        self.assertIn('<option>Recurring cleaning</option>', page)
        self.assertRegex(page, r'<textarea name="notes"[^>]*></textarea>')
        self.assertIn('action="/api/quote"', page)
        article = re.search(r'<article class="post-content">(.*?)</article>', page, re.DOTALL).group(1)
        for fragment in (
            "/services/recurring-cleaning/", "/services/deep-cleaning/",
            "/service-location/park-city/#combined-cleaning-prices", "/service-location/kimball-junction/",
            "/service-location/heber-city/", "/service-location/midway/",
        ):
            self.assertIn(f'href="../..{fragment}"', article)
            path, _, anchor = fragment.partition("#")
            target = (OUTPUT / path.strip("/") / "index.html").read_text(encoding="utf-8")
            if anchor:
                self.assertIn(f'id="{anchor}"', target)
        self.assertIn("I have a two-bedroom condo in Kimball Junction.", article)
        self.assertIn("every other week afterward for those same rooms", article)
        self.assertIn("Look for reviews that describe how later visits went.", article)
        self.assertIn("how a substitute would learn your priorities and who to contact if a room is missed.", article)
        self.assertIn('href="../../reviews/">Sun Ray reviews</a>', article)
        self.assertIn('href="../../blog/how-to-choose-recurring-cleaning-service-park-city/">Choosing a provider</a>', article)
        self.assertIn('href="../../service-location/park-city/#combined-cleaning-prices">Silver Summit</a>', article)
        self.assertIn('href="../../service-location/kimball-junction/">Kimball Junction</a>', article)
        self.assertNotIn("FAQPage", page)
        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1))["@graph"]
        blog_post = next(item for item in graph if item["@type"] == "BlogPosting")
        description = re.search(r'<meta name="description" content="([^"]+)">', page).group(1)
        self.assertEqual(html.unescape(description), blog_post["description"])
        self.assertIn(f'<meta property="og:description" content="{description}">', page)

    def test_quote_only_copy_has_no_multipliers_or_blanket_offers(self):
        def article(slug):
            page = (OUTPUT / "blog" / slug / "index.html").read_text(encoding="utf-8")
            return re.search(r'<article class="post-content">(.*?)</article>', page, re.DOTALL).group(1)

        comparison = article("recurring-vs-deep-cleaning-which-service-need")
        provider = article("how-to-choose-recurring-cleaning-service-park-city")
        kamas = article("kamas-oakley-home-cleaning-eastern-summit-county")
        self.assertIn("Does every recurring visit include descaling?", kamas)
        self.assertIn("confirm which surfaces and tasks your quote covers", kamas)
        self.assertNotIn("effective every time", kamas)
        self.assertNotIn("HEPA-filtered", kamas)
        self.assertIn("data-quote-recurring", kamas)
        self.assertIn("data-quote-both-prices", kamas)
        construction = article("post-construction-cleaning-new-builds-heber-valley")
        quote_sections = [
            comparison, provider,
            re.search(r'<h3>What location details should I share.*?</p>', kamas, re.DOTALL).group(),
            re.search(r'<h2>What to confirm in a new-build cleaning quote</h2>.*?</p>', construction, re.DOTALL).group(),
            re.search(r'<h3>How do I confirm timing for a Heber Valley new-build cleanup\?</h3>.*?</p>', construction, re.DOTALL).group(),
        ]
        forbidden_prices = (
            r"\$\s*\d|\b(?:twice|triple|double)\s+(?:the\s+)?(?:cost|price|rate)\b|"
            r"\b(?:two|three|four|\d+)(?:\s*(?:to|[-–])\s*(?:two|three|four|\d+))?\s+times\b|"
            r"\b(?:same rates|no mileage|no travel fees|without penalty|discounts?|costs more than|rates are generally higher)\b"
        )
        for section in quote_sections:
            visible = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", section)).split())
            self.assertNotRegex(visible.lower(), forbidden_prices)
        self.assertNotRegex(provider, r'(?i)24 hours|no additional cost|we send arrival|rotated into the schedule|we provide a detailed scope')
        self.assertIn("Twice monthly can mean two set visits per month", provider)
        self.assertIn("service route, available timing and any travel costs", kamas)
        self.assertNotRegex(construction, r'(?i)two to three days|costs more than standard residential cleaning')
        self.assertIn("the schedule and the price before booking", construction)

    def test_provider_guide_has_standalone_comparison_and_recurring_buttons(self):
        page = (OUTPUT / "blog/how-to-choose-recurring-cleaning-service-park-city/index.html").read_text(encoding="utf-8")
        photo = "/assets/job-gallery-2026-05/sun-ray-white-kitchen-after-cleaning-32.jpg"
        index = (OUTPUT / "blog/index.html").read_text(encoding="utf-8")
        for markup, image_class in ((page, "post-hero-image"), (index, "blog-card-image")):
            self.assertIn(f'<img class="{image_class}" src="{photo}" alt="White kitchen with an island"', markup)
        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1))["@graph"]
        posting = next(item for item in graph if item["@type"] == "BlogPosting")
        self.assertEqual("https://www.sunray-cleaning.com" + photo, posting["image"])
        article = re.search(r'<article class="post-content">(.*?)</article>', page, re.DOTALL).group(1)
        buttons = re.findall(r'<div class="cta-actions">\s*(<a[^>]+>[^<]+</a>)\s*</div>', article)
        self.assertEqual(buttons, [
            '<a class="button button-outline" href="../../blog/recurring-vs-deep-cleaning-which-service-need/">Compare quotes</a>',
            '<a class="button button-yellow" href="../../contact/#quote-form" data-open-quote data-quote-recurring>Recurring quote</a>',
        ])
        hero = re.search(r'<div class="hero-actions">(.*?)</div>', page, re.DOTALL).group(1)
        self.assertEqual(re.findall(r"<a[^>]+>[^<]+</a>", hero), [
            '<a class="button button-yellow" href="../../contact/#quote-form" data-open-quote data-quote-recurring>Recurring quote</a>',
            '<a class="button button-outline" href="../../blog/">Back to blog</a>',
        ])
        self.assertEqual(2, page.count("data-quote-recurring"))
        self.assertNotIn("data-quote-both-prices", page)

    def test_article_fallback_review_badges_clear_hero_actions(self):
        badge = r'<div class="hero-review-badge"[^>]*>'
        fallback = re.compile(r'<div class="hero-actions">(?:(?!</div>).)*</div>\s*(' + badge + ')', re.DOTALL)
        inline_rule = 'style="position: static; display: flex; margin-top: 12px;"'
        exceptions = {"blog/index.html", "blog/eco-friendly-cleaning-park-city-heber-valley/index.html"}
        styled_routes = []
        for path in OUTPUT.rglob("index.html"):
            relative = path.relative_to(OUTPUT).as_posix()
            page = path.read_text(encoding="utf-8")
            match = fallback.search(page) if relative.startswith("blog/") and relative not in exceptions else None
            with self.subTest(route=relative):
                styled_badges = [tag for tag in re.findall(badge, page) if inline_rule in tag]
                self.assertEqual([match[1]] if match else [], styled_badges)
                if match:
                    styled_routes.append(relative)
        self.assertIn("blog/how-to-choose-recurring-cleaning-service-park-city/index.html", styled_routes)

    def test_stacked_quote_dialog_keeps_its_title_and_full_size_controls(self):
        styles = (OUTPUT / "styles.css").read_text(encoding="utf-8")
        desktop, stacked = styles.split("@media (max-width: 1080px)", 1)
        self.assertRegex(desktop, r'\.quote-modal-inner\s*\{[^}]*grid-template-columns: 0\.82fr 1fr;')
        self.assertRegex(stacked, r'\.quote-modal-inner\s*\{\s*grid-template-columns: minmax\(0, 1fr\);')
        self.assertRegex(stacked, r'\.quote-modal-copy\s*\{[^}]*padding: 12px 66px 12px 14px;')
        self.assertRegex(stacked, r'\.quote-modal-copy > :not\(h2\)\s*\{\s*display: none;')
        self.assertRegex(stacked, r'\.modal-close\s*\{[^}]*width: 44px;\s*height: 44px;')
        self.assertRegex(stacked, r'\.quote-modal \.field :is\(input, select, textarea\)\s*\{\s*font-size: max\(16px, 1rem\);')
        self.assertRegex(stacked, r'\.quote-modal \.field-grid\s*\{\s*grid-template-columns: minmax\(0, 1fr\);')

        for route in ("service-location/park-city", "service-location/kimball-junction"):
            page = (OUTPUT / route / "index.html").read_text(encoding="utf-8")
            self.assertIn(f'href="{STYLE_URL}"', page)
            modal = page.split('<div class="modal-backdrop" data-quote-modal', 1)[1]
            with self.subTest(route=route):
                self.assertIn('aria-labelledby="quote-modal-title"', modal)
                self.assertIn('<h2 id="quote-modal-title">', modal)
                self.assertIn('data-close-quote aria-label="Close quote form"', modal)
                self.assertIn("First name<input", modal)
                self.assertIn("Phone<input", modal)
                self.assertLess(modal.index("First name<input"), modal.index("Phone<input"))

    def test_mobile_quote_access_preserves_both_header_layouts(self):
        contact = (OUTPUT / "contact/index.html").read_text(encoding="utf-8")
        article = (OUTPUT / "blog/kamas-oakley-recurring-kitchen-cleaning/index.html").read_text(encoding="utf-8")
        for page in (contact, article):
            self.assertIn(f'href="{STYLE_URL}"', page)
            self.assertIn('class="nav-toggle" type="button" aria-label="Open menu" aria-expanded="false"', page)
            self.assertIn('class="nav-links" aria-label="Main navigation"', page)
            self.assertIn('href="tel:+18016042189"', page)
            self.assertIn('class="utility-review-badge"', page)
        self.assertRegex(contact, r'<div class="header-actions">.*?href="sms:\+18016042189"')
        self.assertIn('<div class="quote-form-card" id="quote-form" tabindex="-1">', contact)
        self.assertIn('action="/api/quote"', contact)
        self.assertIn('</nav><a class="button button-yellow" href="../../contact/#quote-form">Get a quote</a>', article)
        self.assertRegex(article, r'<div class="cta-actions">\s*<a class="button button-yellow" href="../../contact/#quote-form">Request a quote</a>\s*</div>')
        self.assertIn(f'<script defer src="{GUIDE_SCRIPT_URL}" data-quote-attribution-only data-guide-contacts>', article)

        styles = (OUTPUT / "styles.css").read_text(encoding="utf-8")
        self.assertRegex(styles, r'#quote-form,\s*main :focus-visible\s*\{\s*scroll-margin-block-start: var\(--sticky-header-clearance\);')
        self.assertRegex(styles, r'@media \(max-width: 400px\)\s*\{\s*:root\s*\{\s*--sticky-header-clearance: 138px;\s*\}\s*\.header-actions\s*\{\s*grid-column: 1 / -1;\s*justify-self: stretch;')
        self.assertRegex(styles, r'@media \(max-width: 680px\)\s*\{\s*:root\s*\{\s*--sticky-header-clearance: 82px;')
        self.assertRegex(styles, r'(?s)@media \(max-width: 680px\).*?\.footer-grid\s*\{\s*grid-template-columns: minmax\(0, 1fr\);')
        self.assertRegex(styles, r'\.nav-toggle\s*\{[^}]*width: 44px;\s*height: 44px;')
        self.assertRegex(styles, r'\.nav-links\s*\{[^}]*max-height:[^;]*100svh[^;]*;\s*overflow-y: auto;')
        self.assertRegex(styles, r'\.header-actions,\s*\.nav-row > \.button\s*\{\s*justify-self: end;')

    def test_public_quote_forms_ask_for_timing_and_frequency(self):
        routes = set()
        for path in OUTPUT.rglob("index.html"):
            route = path.relative_to(OUTPUT).as_posix()
            page = path.read_text(encoding="utf-8")
            forms = re.findall(r'<form\b[^>]*action="/api/quote"[^>]*>.*?</form>', page, re.DOTALL)
            for form in forms:
                with self.subTest(route=route):
                    self.assertIn(
                        'When and how often? (optional)<input name="preferred-timing" type="text" '
                        'placeholder="Next week or twice a month">',
                        form,
                    )
                    self.assertEqual(1, form.count('name="preferred-timing"'))
                    notes = re.search(r'<textarea name="notes" placeholder="([^"]+)">', form)
                    self.assertIsNotNone(notes)
                    self.assertNotRegex(notes[1], r"(?i)\baccess\b|preferred timing")
                routes.add(route)
        self.assertTrue({"contact/index.html", "services/recurring-cleaning/index.html",
                         "services/deep-cleaning/index.html"}.issubset(routes))

    def test_contact_describes_local_recurring_and_deep_cleaning_quotes(self):
        description = (
            "Request a quote for weekly, biweekly or monthly house cleaning in Park City, Heber City or Midway. "
            "You can also ask for a one-time deep clean."
        )
        head = (OUTPUT / "contact/index.html").read_text(encoding="utf-8").split("</head>", 1)[0]
        canonical = "https://www.sunray-cleaning.com/contact/"
        self.assertIn("<title>Get a Cleaning Quote | Sun Ray Cleaning</title>", head)
        self.assertIn(f'<link rel="canonical" href="{canonical}">', head)
        self.assertEqual([description], re.findall(r'<meta name="description" content="([^"]*)">', head))
        self.assertEqual([description], re.findall(r'<meta property="og:description" content="([^"]*)">', head))
        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', head, re.DOTALL)[1])["@graph"]
        webpage = next(node for node in graph if node.get("@id") == canonical + "#webpage")
        self.assertEqual(description, webpage["description"])

    def test_contact_spanish_help_matches_the_quote_form(self):
        page = (OUTPUT / "contact/index.html").read_text(encoding="utf-8")
        help_text = re.search(r'<details class="quote-help-es" lang="es">(.*?)</details>', page, re.DOTALL)[1]
        form = re.search(r'<form class="quote-form".*?</form>', page, re.DOTALL)[0]
        for label in ("Recurring cleaning", "Deep clean", "Deep + recurring cleaning", "Request my quote"):
            self.assertIn(f">{label}</strong>", help_text)
            self.assertIn(f">{label}</", form)
        self.assertIn("Limpieza cada dos semanas", help_text)
        self.assertIn("No incluya la dirección exacta ni códigos de acceso", help_text)
        self.assertIn("La cita se confirma por separado", help_text)

    def test_contact_uses_one_inline_quote_form_and_fragment_links(self):
        page = (OUTPUT / "contact/index.html").read_text(encoding="utf-8")
        forms = re.findall(r'<form class="quote-form"[^>]*>.*?</form>', page, re.DOTALL)
        self.assertEqual(1, len(forms))
        form = forms[0]
        self.assertIn('method="post" action="/api/quote"', form)
        self.assertEqual(1, page.count('id="quote-form"'))
        self.assertIn('<div class="quote-form-card" id="quote-form" tabindex="-1">', page)
        self.assertNotIn("data-quote-modal", page)
        self.assertNotIn("data-open-quote", page)
        self.assertNotIn("quote-modal-title", page)
        self.assertEqual(1, page.count(f'src="{QUOTE_SCRIPT_URL}"'))
        self.assertIn(f'href="{STYLE_URL}"', page)

        hrefs = re.findall(r'<a\b[^>]*href="([^"]+)"', page)
        local_quote_links = [href for href in hrefs if urljoin("/contact/", href) in {"/contact/", "/contact/#quote-form"}]
        self.assertEqual(["#quote-form"] * 3, local_quote_links)
        self.assertIn('<a href="#quote-form" aria-current="page">Contact</a>', page)
        self.assertIn('<a class="button button-yellow" href="#quote-form">Get a quote</a>', page)
        self.assertIn('<a href="#quote-form">Get a quote</a>', page)
        self.assertIn('href="sms:+18016042189">Text for pricing</a>', page)
        self.assertIn('<a class="button button-outline" href="sms:+18016042189">Text (801) 604-2189</a>', form)
        self.assertNotIn(">Text instead</a>", form)
        footer = page.split('<footer class="site-footer">', 1)[1].split("</footer>", 1)[0]
        for destination in ("gallery", "reviews", "specials", "discounts"):
            self.assertIn(f'href="../{destination}/"', footer)

        field_names = re.findall(r'<(?:input|select|textarea)\b[^>]*\bname="([^"]+)"', form)
        self.assertEqual(["service-type", "service-area", "home-size", "first-name",
                          "phone", "email", "preferred-timing", "notes"], field_names)
        self.assertIn('name="first-name" type="text" autocomplete="given-name" required', form)
        self.assertIn('name="phone" type="tel" autocomplete="tel" required', form)
        self.assertIn('name="home-size" type="text" required', form)
        self.assertIn('name="service-area" type="text" required', form)
        self.assertIn('<select name="service-type" required>', form)
        self.assertEqual(
            ["Choose one", "Recurring cleaning", "Deep clean", "Deep + recurring cleaning",
             "Private second-home cleaning", "Move-in / move-out",
             "Short-term rental turnover (lower priority; when capacity allows)", "Not sure yet"],
            re.findall(r"<option[^>]*>([^<]+)</option>", form),
        )
        self.assertIn("Leave entry codes and travel details off the form.", form)
        self.assertIn('class="quote-trustmark"', form)
        self.assertLess(page.index("<h1>Recurring cleaning quotes</h1>"), page.index(form))
        self.assertLess(page.index(form), page.index('class="page-hero-media"'))
        self.assertLess(page.index(form), page.index('class="section trustindex-feature-band"'))

    def test_contact_text_quote_example_is_optional_and_separate_from_submission(self):
        page = (OUTPUT / "contact/index.html").read_text(encoding="utf-8")
        after_form = page.split("</form>", 1)[1]
        help_text = re.search(r'<details class="text-quote-help">(.*?)</details>', after_form, re.DOTALL)[1]
        self.assertIn("<summary>What should I text for a quote?</summary>", help_text)
        self.assertIn("(801) 604-2189", help_text)
        self.assertLess(help_text.index("every other week"), help_text.index("one-time deep clean"))
        self.assertIn("Kimball Junction", help_text)
        self.assertIn("separate prices", help_text)
        self.assertIn("Leave out your street address and entry codes", help_text)
        self.assertNotRegex(help_text, r"<(?:input|button|script|a )")
        self.assertNotIn("sms:+18016042189?", page)

    def test_contact_text_button_can_use_more_width_on_phones(self):
        page = (OUTPUT / "contact/index.html").read_text(encoding="utf-8")
        head = page.split("</head>", 1)[0]
        self.assertRegex(
            head,
            r'@media \(max-width: 680px\)\s*\{\s*'
            r'\.contact-quote-grid \.form-actions a\[href\^="sms:"\]\s*\{\s*'
            r'min-width:\s*0;\s*max-width:\s*min\(100%, 240px\);\s*'
            r'overflow-wrap:\s*anywhere;\s*\}\s*\}',
        )

    def test_existing_utility_bars_offer_separate_call_and_text_links(self):
        source_bars = re.compile(r'<div class="utility-bar"><div class="container"><span>.*?</span>'
                                 r'<a href="tel:\+18016042189">Call or text \(801\) 604-2189</a>', re.DOTALL)
        actions = (
            '<div class="utility-contact-actions">'
            '<a href="tel:+18016042189">Call (801) 604-2189</a>'
            '<a href="sms:+18016042189" aria-label="Text us at (801) 604-2189">Text us</a>'
            '</div>'
        )
        builder = runpy.run_path(str(ROOT / "tools" / "build-cloudflare-preview.py"))
        action_count = 0
        for source, route in builder["build_route_map"]().items():
            output = builder["output_path_for"](route)
            if not output.is_file():
                continue
            with self.subTest(route=route):
                page = output.read_text(encoding="utf-8")
                expected = bool(source_bars.search((ROOT / source).read_text(encoding="utf-8-sig")))
                self.assertEqual(int(expected), page.count(actions))
                self.assertEqual(int(expected), page.count(".utility-contact-actions a:focus-visible"))
                if expected:
                    self.assertIn(actions + '\n<div class="utility-review-badge"', page)
                    self.assertNotRegex(page, source_bars)
                    self.assertIn(
                        ".utility-contact-actions a { display: inline-flex; align-items: center; min-height: 44px;",
                        page,
                    )
                action_count += expected
        self.assertGreater(action_count, 0)

    def test_center_creek_coverage_and_quote_choices(self):
        route = "/service-location/center-creek/"
        page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
        canonical = "https://www.sunray-cleaning.com" + route
        self.assertIn(f'<link rel="canonical" href="{canonical}">', page)
        self.assertNotRegex(page, r"(?i)Center Creek(?:\s+in|,)\s+(?:Daniel|Heber City)")
        hero = re.search(r'<section class="page-hero">.*?</section>', page, re.DOTALL)[0]
        self.assertIn("<h1>House cleaning in Center Creek</h1>", hero)
        self.assertIn("Heber Valley, Wasatch County, Utah", hero)
        self.assertIn("Center Creek, east of Heber City", hero)
        self.assertIn("weekly, every-other-week or monthly", hero)
        links = re.findall(r'<a class="button[^"]*" href="([^"]+)"([^>]*)>([^<]+)</a>', hero)
        self.assertEqual([
            ("/contact/#quote-form", " data-open-quote data-quote-recurring", "Recurring cleaning quote"),
            ("/contact/#quote-form", " data-open-quote data-quote-deep-clean", "Deep cleaning quote"),
            ("sms:+18016042189", "", "Text (801) 604-2189"),
        ], [(urljoin(route, href), attrs, label) for href, attrs, label in links])
        self.assertIn('<a href="../../service-location/daniel/">Daniel</a>', page)
        self.assertIn("Enter Center Creek in <strong>City or neighborhood</strong>", page)
        self.assertIn("the size of the whole house in <strong>Home size</strong>", page)
        self.assertIn("the kitchen, hall bath and entryway every other week", page)
        self.assertIn("confirm coverage and availability for your home. Pricing is by quote.", page)
        for label, field in (("City or neighborhood", "service-area"), ("Home size", "home-size"), ("Notes", "notes")):
            self.assertRegex(page, rf'<label[^>]*>{label}<(?:input|textarea) name="{field}"')
        self.assertIn(f'src="{QUOTE_SCRIPT_URL}"', page)
        self.assertIn('id="quote-form"', (OUTPUT / "contact/index.html").read_text(encoding="utf-8"))

        title = re.search(r"<title>([^<]+)</title>", page)[1]
        description = re.search(r'<meta name="description" content="([^"]+)">', page)[1]
        self.assertIn(f'<meta property="og:title" content="{title}">', page)
        self.assertIn(f'<meta property="og:description" content="{description}">', page)
        nodes = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL)[1])["@graph"]
        webpage = next(node for node in nodes if node.get("@id") == canonical + "#webpage")
        self.assertEqual((title, description, "House cleaning in Center Creek"),
                         (webpage["name"], webpage["description"], webpage["headline"]))
        self.assertNotIn("address", webpage)

    def test_heber_city_explains_how_to_quote_selected_rooms(self):
        page = (OUTPUT / "service-location/heber-city/index.html").read_text(encoding="utf-8")
        plan = re.search(
            r'<p class="eyebrow">Local cleaning plan</p>\s*<h2>([^<]+)</h2>\s*<p>(.*?)</p>',
            page, re.DOTALL,
        )
        self.assertIsNotNone(plan)
        self.assertEqual("How do I get a recurring quote for just a few rooms?", plan[1])
        self.assertIn("for the whole house, such as 3 bedrooms and 2 bathrooms", plan[2])
        self.assertIn("Every other week, please clean the kitchen and downstairs bathroom", plan[2])
        self.assertIn("Quote the guest room separately when needed and skip the other bedrooms", plan[2])
        self.assertIn("Confirm the rooms and price before booking", plan[2])
        refresh = runpy.run_path(str(ROOT / "tools" / "refresh-location-pages.py"))
        heber = next(entry for entry in refresh["PAGES"] if entry["slug"] == "heber-city")
        self.assertEqual(plan[1], heber["plan_title"])
        for version in (page, refresh["page_html"](heber)):
            self.assertRegex(
                version,
                r"(?i)(?:Weekly cleaning is about 52 visits a year, twice-monthly is 24, "
                r"every other week is about 26, and monthly is 12|monthly cleaning means 12 visits, "
                r"twice a month means 24, and every other week means about 26)",
            )
            self.assertIn("data-open-quote data-quote-recurring>Request recurring quotes</a>", version)
        self.assertEqual(re.sub(r"</?strong>", "", plan[2]), heber["plan_copy"])
        for label, field in (
            ("Home size", "home-size"),
            ("Notes", "notes"),
        ):
            with self.subTest(field=field):
                self.assertIn(f"<strong>{label}</strong>", plan[2])
                self.assertRegex(page, rf'<label[^>]*>{re.escape(label)}\s*<(?:input|select|textarea) name="{field}"')

    def test_snyderville_offers_recurring_and_one_time_deep_cleaning_quotes(self):
        route = "/service-location/snyderville/"
        page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
        canonical = "https://www.sunray-cleaning.com" + route
        self.assertIn(f'<link rel="canonical" href="{canonical}">', page)
        hero = re.search(r'<section class="page-hero">.*?</section>', page, re.DOTALL).group(0)
        self.assertIn("<h1>Recurring house cleaning in Snyderville</h1>", hero)
        self.assertIn("weekly, every-other-week or monthly cleaning near Kimball Junction and Silver Creek", hero)
        self.assertIn("one-time deep clean", hero)
        links = re.findall(r'<a class="button[^"]*" href="([^"]+)"([^>]*)>([^<]+)</a>', hero)
        self.assertEqual(
            [
                ("/contact/#quote-form", " data-open-quote data-quote-recurring", "Recurring cleaning quote"),
                ("/contact/#quote-form", " data-open-quote data-quote-deep-clean", "Deep cleaning quote"),
                ("sms:+18016042189", "", "Text (801) 604-2189"),
            ],
            [(urljoin(route, href), attrs, label) for href, attrs, label in links],
        )
        quote_footer = re.search(r'<section class="section section-navy cta-band">.*?</section>', page, re.DOTALL).group(0)
        self.assertIn('href="../../contact/#quote-form" data-open-quote>Get a quote</a>', quote_footer)
        self.assertIn(f'src="{QUOTE_SCRIPT_URL}"', page)
        self.assertIn("<option>Private second-home cleaning</option>", page)
        self.assertIn("<option>Move-in / move-out</option>", page)
        self.assertEqual(page.count('data-quote-both-prices'), 1)
        self.assertIn('<a class="button button-yellow" href="../../contact/#quote-form" data-open-quote data-quote-both-prices>Request both prices</a>', page)
        self.assertIn('<p>Want a deep clean before regular visits? Ask for the cost of the first clean and the price per recurring visit separately.</p>', page)
        self.assertIn('<option>Deep + recurring cleaning</option>', page)
        question = "<summary>Can I get a quote for cleaning every other week in Snyderville?</summary>"
        answer = "Yes. Ask for weekly, every-other-week or monthly visits. Include your home size, any pets and the rooms you want cleaned so we can quote each visit."
        self.assertIn(f'{question}<div class="answer">{answer}</div>', page)
        nodes = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL)[1])["@graph"]
        faq = next(node for node in nodes if node.get("@id") == canonical + "#faq")
        self.assertEqual(answer, next(q["acceptedAnswer"]["text"] for q in faq["mainEntity"]
                                      if f'<summary>{q["name"]}</summary>' == question))

        refresh = runpy.run_path(str(ROOT / "tools" / "refresh-location-pages.py"))
        data = next(entry for entry in refresh["PAGES"] if entry["slug"] == "snyderville")
        source = (ROOT / "service-location/snyderville-gpt.html").read_text(encoding="utf-8-sig")
        generated = refresh["page_html"](data)
        for version in (source, generated):
            self.assertIn('<p>Want a deep clean before regular visits? Ask for the cost of the first clean and the price per recurring visit separately.</p>', version)
            self.assertIn('<a class="button button-yellow" href="../contact-gpt.html#quote-form" data-open-quote data-quote-both-prices>Request both prices</a>', version)
        self.assertEqual(re.search(r'<section class="page-hero">.*?</section>', source, re.DOTALL)[0],
                         re.search(r'<section class="page-hero">.*?</section>', generated, re.DOTALL)[0])
        self.assertEqual(re.search(r"<style>.*?</style>", source, re.DOTALL)[0],
                         re.search(r"<style>.*?</style>", generated, re.DOTALL)[0])
        self.assertIn(f'{question}<div class="answer">{answer}</div>', generated)

    def test_promontory_prioritizes_recurring_quotes_and_explains_room_scope(self):
        route = "/service-location/promontory/"
        page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
        title = "Promontory Recurring House Cleaning | Park City, UT | Sun Ray"
        description = (
            "Request weekly or every-other-week house cleaning in Promontory, Park City, Utah. "
            "Tell Sun Ray which rooms need regular or occasional attention, or ask for a one-time deep clean."
        )
        self.assertIn(f"<title>{title}</title>", page)
        self.assertIn(f'<meta property="og:title" content="{title}">', page)
        self.assertIn(f'<meta name="description" content="{description}">', page)
        self.assertIn(f'<meta property="og:description" content="{description}">', page)
        self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com{route}">', page)
        hero = re.search(r'<section class="page-hero promontory-hero">.*?</section>', page, re.DOTALL).group(0)
        choices = re.findall(r'<a [^>]*href="([^"]+)" data-open-quote data-quote-([\w-]+)>([^<]+)</a>', hero)
        self.assertEqual([
            ("../../contact/#quote-form", "recurring", "Recurring cleaning quote"),
            ("../../contact/#quote-form", "deep-clean", "Deep cleaning quote"),
        ], choices)
        self.assertLess(hero.index("Deep cleaning quote"), hero.index('<p class="lead">'))
        self.assertIn('href="sms:+18016042189">Text (801) 604-2189</a>', hero)
        main = re.search(r"<main>.*?</main>", page, re.DOTALL).group(0)
        for guidance in (
            '<a href="../../services/recurring-cleaning/">recurring house cleaning</a>',
            "Every other week, please clean the kitchen and main bathroom.",
            "quote cleaning the guest bedroom once a month",
            "confirm the rooms, any occasional tasks and the timing before booking",
            "Leave entry codes and access instructions off the form.",
            "Pricing is by quote.",
        ):
            self.assertIn(guidance, main)
        self.assertNotRegex(main, r"(?i)airbnb|vrbo|turnover|webflow|preview")
        self.assertEqual(1, page.count(f'src="{QUOTE_SCRIPT_URL}"'))
        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1))["@graph"]
        webpage = next(node for node in graph if node["@type"] == "WebPage")
        self.assertEqual((title, description), (webpage["name"], webpage["description"]))
        faq = next(node for node in graph if node["@type"] == "FAQPage")
        visible = re.findall(r'<details><summary>(.*?)</summary><div class="answer">(.*?)</div></details>', main)
        self.assertEqual(3, len(visible))
        self.assertEqual(
            [(question, faq_answer_text(answer)) for question, answer in visible],
            [(entry["name"], entry["acceptedAnswer"]["text"]) for entry in faq["mainEntity"]],
        )

    def test_red_ledges_prioritizes_recurring_cleaning_and_separates_the_first_visit(self):
        route = "/service-location/red-ledges/"
        page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
        title = "Red Ledges Recurring House Cleaning | Heber City, UT | Sun Ray"
        description = "Request weekly, biweekly or monthly house cleaning for your Red Ledges home in Heber City. Ask for a separate quote for an optional first deep clean."
        headline = "Recurring cleaning in Red Ledges"
        self.assertIn(f"<title>{title}</title>", page)
        self.assertIn(f'<meta property="og:title" content="{title}">', page)
        self.assertIn(f'<meta name="description" content="{description}">', page)
        self.assertIn(f'<meta property="og:description" content="{description}">', page)
        self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com{route}">', page)
        self.assertIn('<meta name="robots" content="index, follow">', page)
        hero = re.search(r'<section class="page-hero red-ledges-hero">.*?</section>', page, re.DOTALL).group()
        self.assertIn(f"<h1>{headline}</h1>", hero)
        self.assertIn("weekly, biweekly or monthly house cleaning for Red Ledges homes in Heber City", hero)
        self.assertIn('href="../../contact/#quote-form" data-open-quote data-quote-recurring>Recurring cleaning quote</a>', hero)
        self.assertEqual(1, page.count("data-quote-recurring"))
        self.assertIn("kitchen counters, bathrooms and entry floors every other week", page)
        self.assertIn('href="../../contact/#quote-form" data-open-quote data-quote-both-prices>Request both prices</a>', page)
        self.assertEqual(1, page.count("data-quote-both-prices"))
        self.assertIn('href="../../services/deep-cleaning/">one-time deep cleaning</a>', page)
        self.assertIn('private second homes in Red Ledges and elsewhere in <a href="../../service-location/heber-city/">Heber City</a>', page)
        self.assertNotIn('second-home-cleaning-park-city', page.split('<main', 1)[1].split('</main>', 1)[0])
        self.assertIn('href="../../services/move-in-move-out-cleaning/">residential move-in and move-out cleaning</a>', page)
        self.assertIn('href="../../contact/#quote-form" data-open-quote>Get a quote</a>', page)
        self.assertIn('href="tel:+18016042189">Call Sun Ray</a>', page)
        self.assertIn('href="sms:+18016042189">Text Sun Ray</a>', page)
        self.assertIn(f'src="{QUOTE_SCRIPT_URL}"', page)
        self.assertIn('action="/api/quote"', page)
        page_without_quote_choices = re.sub(
            r'<select\b[^>]*\bname="service-type"[^>]*>.*?</select>', "", page, flags=re.IGNORECASE | re.DOTALL
        )
        self.assertNotRegex(page_without_quote_choices, r"(?i)\bpreview\b|guest stays|guest-ready|turnover|airbnb|vrbo|\binsured\b|alt=\"[^\"]*red ledges")
        schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1))["@graph"]
        webpage = next(item for item in schema if item["@type"] == "WebPage")
        self.assertEqual((title, description, headline), (webpage["name"], webpage["description"], webpage["headline"]))
        faq = next(item for item in schema if item["@type"] == "FAQPage")
        visible = re.findall(r'<details open>\s*<summary>(.*?)</summary>\s*<div class="answer">(.*?)</div>\s*</details>', page, re.DOTALL)
        self.assertEqual(len(visible), 2)
        self.assertEqual(
            [(question, faq_answer_text(answer)) for question, answer in visible],
            [(item["name"], item["acceptedAnswer"]["text"]) for item in faq["mainEntity"]],
        )

    def test_service_area_directory_prioritizes_neighborhoods_and_quote_choices(self):
        route = "/service-areas/"
        page = (OUTPUT / "service-areas/index.html").read_text(encoding="utf-8")
        title = "House Cleaning Areas | Park City, Heber City &amp; Midway, UT"
        description = "Find Sun Ray house cleaning in Park City, Heber City, Midway and Kamas, Utah. See Silver Summit and Kimball Junction coverage and request recurring or deep cleaning."
        headline = "Find house cleaning in your area"
        self.assertIn(f"<title>{title}</title>", page)
        self.assertIn(f'<meta property="og:title" content="{title}">', page)
        self.assertIn(f'<meta name="description" content="{description}">', page)
        self.assertIn(f'<meta property="og:description" content="{description}">', page)
        self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com{route}">', page)
        self.assertIn('<meta name="robots" content="index, follow">', page)
        main = re.search(r"<main>.*?</main>", page, re.DOTALL).group()
        hero = re.search(r'<section class="page-hero">.*?</section>', main, re.DOTALL).group()
        self.assertIn(f"<h1>{headline}</h1>", hero)
        self.assertIn("Sun Ray Cleaning Services offers weekly, biweekly or monthly recurring house cleaning and one-time deep cleaning", hero)
        self.assertIn('href="../service-location/park-city/#combined-cleaning-prices">Silver Summit</a>', hero)
        self.assertIn('href="../service-location/kimball-junction/">Kimball Junction</a>', hero)
        self.assertIn('id="combined-cleaning-prices"', (OUTPUT / "service-location/park-city/index.html").read_text(encoding="utf-8"))
        counties = main.index('id="counties-title"')
        for city, label in (("park-city", "Park City"), ("heber-city", "Heber City"), ("midway", "Midway"), ("kamas", "Kamas")):
            card = f'href="../service-location/{city}/"><h3>{label}</h3>'
            self.assertLess(main.index(card), counties)
        for county in ("summit-county", "wasatch-county"):
            self.assertIn(f'href="../service-location/{county}/"', main[counties:])
        for target in ("services/recurring-cleaning", "services/deep-cleaning", "services/move-in-move-out-cleaning", "second-home-cleaning-park-city"):
            self.assertIn(f'href="../{target}/"', main)
        for intent, label in (("recurring", "Recurring cleaning quote"), ("deep-clean", "Deep cleaning quote")):
            self.assertIn(f'href="../contact/#quote-form" data-open-quote data-quote-{intent}>{label}</a>', main)
            self.assertEqual(1, page.count(f"data-quote-{intent}"))
        self.assertIn('href="tel:+18016042189">Call Sun Ray</a>', main)
        self.assertIn('href="sms:+18016042189">Text Sun Ray</a>', main)
        self.assertIn('id="quote-form"', (OUTPUT / "contact/index.html").read_text(encoding="utf-8"))
        self.assertNotRegex(main, r"(?i)\bhubs?\b|airbnb|vrbo|turnover|seo-answer-network")
        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1))["@graph"]
        web_page = next(node for node in graph if node["@type"] == "WebPage")
        self.assertEqual((html.unescape(title), headline, description), (web_page["name"], web_page["headline"], web_page["description"]))
        faq = next(node for node in graph if node["@type"] == "FAQPage")
        visible = re.findall(r'<details><summary>(.*?)</summary><div class="answer">(.*?)</div></details>', main)
        self.assertEqual(2, len(visible))
        self.assertEqual(
            [(question, faq_answer_text(answer)) for question, answer in visible],
            [(item["name"], item["acceptedAnswer"]["text"]) for item in faq["mainEntity"]],
        )

    def test_public_quote_scripts_and_article_contact_handoffs(self):
        expected_articles = {
            "/blog/fall-cleaning-checklist-before-first-snow-park-city-heber/",
            "/blog/kamas-oakley-recurring-kitchen-cleaning/",
            "/blog/move-in-move-out-cleaning-park-city-heber-valley/",
            "/blog/pre-fall-cleaning-plan-park-city-heber-midway/",
            "/blog/summer-dust-pollen-smoke-cleaning-tips-park-city/",
            "/blog/wasatch-county-move-in-cleaning-summer-relocations/",
            "/blog/winter-entryway-floor-care-ice-melt-park-city-heber/",
        }
        contact = (OUTPUT / "contact/index.html").read_text(encoding="utf-8")
        self.assertIn('id="quote-form"', contact)
        self.assertEqual((ROOT / "quote-modal-gpt.js").read_bytes(), (OUTPUT / "quote-modal.js").read_bytes())
        actual_articles = set()
        for entry in ET.parse(OUTPUT / "sitemap.xml").findall("{*}url"):
            loc = entry.findtext("{*}loc")
            route = urlsplit(loc).path
            page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
            with self.subTest(route=route):
                scripts = re.findall(r'<script\b[^>]*\bsrc="[^"]*quote-modal\.js(?:\?[^"]*)?"[^>]*>', page)
                self.assertEqual(1, len(scripts))
                if route not in expected_articles:
                    self.assertIn(f'src="{QUOTE_SCRIPT_URL}"', scripts[0])
                    self.assertNotIn("data-guide-contacts", scripts[0])
                if "data-quote-attribution-only" in scripts[0]:
                    actual_articles.add(route)
                    self.assertEqual(f'<script defer src="{GUIDE_SCRIPT_URL}" data-quote-attribution-only data-guide-contacts>', scripts[0])
                    if route in {"/blog/kamas-oakley-recurring-kitchen-cleaning/", "/blog/wasatch-county-move-in-cleaning-summer-relocations/"}:
                        self.assertEqual(1, page.count('class="nav-toggle"'))
                    self.assertNotRegex(page, r'\bonclick\s*=|querySelector(?:All)?\(["\x27]\.nav-toggle')
                    hrefs = re.findall(r'<a\b[^>]*\bhref="([^"]+)"', page)
                    targets = [urlsplit(urljoin(loc, href)) for href in hrefs]
                    quote_targets = [target for target in targets if target.netloc == urlsplit(loc).netloc and target.path == "/contact/"]
                    self.assertTrue(quote_targets)
                    self.assertTrue(all(target.fragment in {"", "quote-form"} for target in quote_targets))
        self.assertEqual(expected_articles, actual_articles)

    def test_services_directory_offers_local_recurring_and_deep_quote_choices(self):
        page = (OUTPUT / "services/index.html").read_text(encoding="utf-8")
        title = "Park City &amp; Heber House Cleaning | Recurring &amp; Deep Cleaning"
        description = "Get a quote for recurring house cleaning in Park City, Heber City or Midway. Park City service includes Silver Summit and Kimball Junction. Ask about a separate one-time deep clean."
        self.assertIn(f"<title>{title}</title>", page)
        self.assertIn(f'<meta property="og:title" content="{title}">', page)
        self.assertIn(f'<meta name="description" content="{description}">', page)
        self.assertIn(f'<meta property="og:description" content="{description}">', page)
        self.assertIn('<link rel="canonical" href="https://www.sunray-cleaning.com/services/">', page)

        hero = re.search(r'<section class="page-hero">.*?</section>', page, re.DOTALL).group(0)
        heading = "Recurring house cleaning and deep cleaning"
        self.assertIn(f"<h1>{heading}</h1>", hero)
        self.assertIn("Request weekly, every-other-week or monthly house cleaning in Park City, Heber City or Midway. Park City service includes Silver Summit and Kimball Junction.", hero)
        actions = re.findall(r'<a [^>]*href="([^"]+)" data-open-quote data-quote-([\w-]+)>([^<]+)</a>', hero)
        self.assertEqual([
            ("/contact/#quote-form", "recurring", "Recurring cleaning quote"),
            ("/contact/#quote-form", "deep-clean", "Deep cleaning quote"),
            ("/contact/#quote-form", "both-prices", "Quote deep + recurring"),
        ], [(urljoin("/services/", href), intent, label) for href, intent, label in actions])
        self.assertIn('href="../contact/#quote-form" data-open-quote>Get a quote</a>', page)
        self.assertIn('href="sms:+18016042189">Text (801) 604-2189</a>', hero)
        self.assertIn('id="quote-form"', (OUTPUT / "contact/index.html").read_text(encoding="utf-8"))

        panels = re.findall(r'<a class="service-image-panel" href="([^"]+)".*?<span>([^<]+)</span></a>', page, re.DOTALL)
        self.assertEqual([
            ("/services/recurring-cleaning/", "Recurring cleaning"),
            ("/services/deep-cleaning/", "One-time deep cleaning"),
            ("/second-home-cleaning-park-city/", "Private second-home cleaning"),
            ("/services/move-in-move-out-cleaning/", "Move-in and move-out cleaning"),
        ], [(urljoin("/services/", href), label) for href, label in panels])
        self.assertIn("a separate price for the optional first deep clean and a price per regular visit", page)
        ancillary_removed = re.sub(
            r'<section\b[^>]*aria-labelledby="turnover-availability-title"[^>]*>.*?</section>',
            "",
            page,
            flags=re.IGNORECASE | re.DOTALL,
        )
        ancillary_removed = re.sub(
            r'<select\b[^>]*\bname="service-type"[^>]*>.*?</select>',
            "",
            ancillary_removed,
            flags=re.IGNORECASE | re.DOTALL,
        )
        self.assertNotRegex(ancillary_removed, r"(?i)\b(?:airbnb|vrbo|short.?term[- ]rental|guest[- ]turnover)\b")
        for label, target in (
            ("Silver Summit", "park-city/#combined-cleaning-prices"),
            ("Kimball Junction", "kimball-junction/"),
        ):
            self.assertIn(f'href="../service-location/{target}">{label}</a>', page)
            self.assertTrue((OUTPUT / "service-location" / target.split("/")[0] / "index.html").is_file())
        self.assertEqual(1, page.count('<form class="quote-form"'))
        self.assertEqual(1, page.count(f'src="{QUOTE_SCRIPT_URL}"'))

        schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL)[1])
        graph = schema["@graph"]
        service = next(node for node in graph if node.get("@type") == "Service")
        self.assertEqual(heading, service["name"])
        self.assertEqual("https://www.sunray-cleaning.com/services/", service["url"])
        webpage = next(node for node in graph if node.get("@type") == "WebPage")
        self.assertEqual(html.unescape(title), webpage["name"])
        self.assertEqual(description, webpage["description"])
        faq = next(node for node in graph if node.get("@type") == "FAQPage")
        visible = re.findall(r'<details><summary>([^<]+)</summary><div class="answer">([^<]+)</div>', page)
        self.assertEqual(
            [(entry["name"], entry["acceptedAnswer"]["text"]) for entry in faq["mainEntity"]],
            [(html.unescape(question), html.unescape(answer)) for question, answer in visible],
        )
        self.assertEqual(2, len(visible))

    def test_residential_service_pages_explain_one_quote_for_both_visits(self):
        park_city = (OUTPUT / "service-location" / "park-city" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="park-city-route-priority-title"', park_city)

        def visible_text(value):
            value = html.unescape(re.sub(r"<[^>]+>", " ", value))
            value = re.sub(r"\s+", " ", value).strip()
            return re.sub(r"\s+([.,;:!?])", r"\1", value)

        for slug in ("recurring-cleaning", "deep-cleaning"):
            with self.subTest(service=slug):
                page = (OUTPUT / "services" / slug / "index.html").read_text(encoding="utf-8")
                anchor = "combined-cleaning-prices" if slug == "recurring-cleaning" else "park-city-route-priority-title"
                self.assertIn(f'href="../../service-location/park-city/#{anchor}">Silver Summit</a>', page)
                self.assertEqual(park_city.count(f'id="{anchor}"'), 1)
                self.assertIn('href="../../service-location/kimball-junction/">Kimball Junction</a>', page)
                self.assertIn('href="../../blog/behind-the-scenes-first-clean-what-to-expect-park-city-heber/">first home clean guide</a>', page)
                both_prices = 'href="../../contact/#quote-form" data-open-quote data-quote-both-prices>Request both prices</a>'
                self.assertEqual(2, page.count("data-quote-both-prices"))
                hero = re.search(r'<section class="page-hero"[^>]*>.*?</section>', page, re.DOTALL).group(0)
                end = re.search(r'<section class="section section-navy cta-band">.*?</section>', page, re.DOTALL).group(0)
                self.assertIn('href="../../contact/#quote-form" data-open-quote>Get a quote</a>', end)
                if slug == "deep-cleaning":
                    standalone = 'href="../../contact/#quote-form" data-open-quote data-quote-deep-clean>Deep cleaning quote</a>'
                    self.assertIn(standalone, hero)
                    self.assertIn(both_prices, hero)
                    self.assertIn(both_prices, page.split(hero, 1)[1])
                    self.assertLess(hero.index(standalone), hero.index(both_prices))
                    self.assertIn("separate prices for the first clean and each weekly, biweekly or monthly visit", hero)
                    self.assertIn('href="sms:+18016042189">Text (801) 604-2189</a>', hero)
                    self.assertIn('href="../../contact/#quote-form" data-open-quote data-quote-deep-clean>Request a deep-cleaning quote</a>', page)
                    self.assertEqual(2, page.count("data-quote-deep-clean"))
                    self.assertRegex(page, r'[Cc]hoose <strong>Deep \+ recurring cleaning</strong> in <strong>Service type</strong>')
                    self.assertIn('standalone visit, choose <strong>Deep clean</strong>', page)
                    self.assertIn('twice a month, preferably in the first and third weeks', page)
                else:
                    self.assertIn(both_prices, page)
                    self.assertIn('every other week', page)
                    self.assertIn("Our Park City route includes Silver Summit and Kimball Junction.", hero)
                    self.assertIn('href="../../contact/#quote-form" data-open-quote data-quote-recurring>Recurring cleaning quote</a>', hero)
                    self.assertEqual(2, page.count("data-quote-recurring"))
                    self.assertIn("Monthly or every other week?", page)
                    self.assertIn('href="../../contact/#quote-form" data-open-quote data-quote-recurring>Compare recurring quotes</a>', page)
                    self.assertIn('href="sms:+18016042189">Text (801) 604-2189</a>', hero)
                    self.assertIn('class="combined-prices-link" aria-describedby="combined-prices-help" ' + both_prices, hero)
                    self.assertIn('id="combined-prices-help">Ask for separate prices for the first deep clean and each regular visit.</p>', hero)
                    self.assertLess(hero.index("Recurring cleaning quote"), hero.index(">Request both prices"))
                    self.assertNotIn('href="#combined-cleaning-prices"', hero)
                    self.assertRegex(page, r'\.combined-prices-link\s*\{[^}]*display: inline-flex;[^}]*min-height: 44px;[^}]*margin-top: 12px;')
                    self.assertRegex(page, r'#combined-cleaning-prices\s*\{\s*scroll-margin-top: 120px;')
                    self.assertRegex(page, r'@media \(max-width: 680px\)\s*\{\s*#combined-cleaning-prices\s*\{\s*scroll-margin-top: 180px;')
                    styles = re.search(r"<style>(.*?)</style>", page, re.DOTALL).group(1)
                    mobile = styles.split("@media (max-width: 680px)", 1)[1]
                    self.assertRegex(mobile, r"\.page-hero \.page-hero-grid\s*\{\s*grid-template-columns:\s*minmax\(0,\s*1fr\);")
                    self.assertRegex(mobile, r"\.page-hero \.page-hero-grid > \*\s*\{\s*min-width:\s*0;")
                    self.assertRegex(mobile, r"\.page-hero \.hero-actions \.button\s*\{[^}]*min-height:\s*48px;")
                    self.assertEqual(1, page.count('id="combined-cleaning-prices"'))
                    combined = re.search(r'<section[^>]*id="combined-cleaning-prices"[^>]*>.*?</section>', page, re.DOTALL).group(0)
                    self.assertIn('<div class="faq"><details open><summary>How do I request a first deep clean and recurring prices together?</summary>', combined)
                    self.assertIn("A first deep clean is optional. Sun Ray can quote it separately from the price per recurring visit.", combined)
                    self.assertIn('to start with <strong>Deep + recurring cleaning</strong> selected and an editable request in <strong>Notes</strong>', combined)
                    self.assertEqual(1, combined.count("data-quote-both-prices"))
                    self.assertLess(combined.index("price per recurring visit."), combined.index("data-quote-both-prices"))
                    self.assertLess(combined.index("data-quote-both-prices"), combined.index("to start with <strong>Deep + recurring cleaning"))
                    self.assertIn(both_prices, combined)
                    seasonal = re.search(r'<summary>Can I request recurring cleaning for only certain months at my second home\?</summary><div class="answer">(.*?)</div>', combined, re.DOTALL).group(1)
                    self.assertIn("at your private second home", seasonal)
                    self.assertIn("months or date range and how often", seasonal)
                    self.assertIn("every other week from December through March", seasonal)
                    self.assertIn("confirm the quote and availability", seasonal)
                self.assertIn('<strong>Notes</strong>', page)
                self.assertIn('price per visit', page)

                schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1))
                faq = next(item for item in schema["@graph"] if item["@type"] == "FAQPage")
                expected = {item["name"]: item["acceptedAnswer"]["text"] for item in faq["mainEntity"]}
                visible = re.findall(r'<details(?: open)?>\s*<summary>(.*?)</summary>\s*<div class="answer">(.*?)</div>\s*</details>', page, re.DOTALL)
                self.assertEqual(
                    {visible_text(question): faq_answer_text(answer) for question, answer in visible}, expected
                )
                self.assertEqual(2, page.count("<details open>"))
    def test_homepage_search_metadata_describes_recurring_cleaning_options(self):
        title = "House Cleaning in Park City, Heber City &amp; Midway | Sun Ray"
        description = "Get a quote for weekly, biweekly or monthly house cleaning in Park City, Heber City or Midway, Utah. You can also request a one-time deep clean."
        source = (ROOT / "index-gpt.html").read_text(encoding="utf-8")
        homepage = (OUTPUT / "index.html").read_text(encoding="utf-8")
        for page in (source, homepage):
            self.assertIn(f"<title>{title}</title>", page)
            self.assertIn(f'<meta name="description" content="{description}">', page)
            self.assertIn(f'<meta property="og:title" content="{title}">', page)
            self.assertIn(f'<meta property="og:description" content="{description}">', page)

        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', homepage, re.DOTALL).group(1))["@graph"]
        webpage = next(item for item in graph if item["@type"] == "WebPage")
        self.assertEqual(html.unescape(title), webpage["name"])
        self.assertEqual(description, webpage["description"])

    def test_homepage_links_to_three_homeowner_guides_in_order(self):
        homepage = (OUTPUT / "index.html").read_text(encoding="utf-8")
        guides = re.search(
            r'<h2>Helpful guides for local homeowners\.</h2>\s*</div>\s*<div class="blog-grid">(.*?)</div>',
            homepage, re.DOTALL,
        ).group(1)
        cards = re.findall(r'<a class="blog-card" href="([^"]+)">(.*?)</a>', guides, re.DOTALL)
        routes = [urljoin("/", href) for href, _ in cards]
        self.assertEqual([
            "/blog/how-to-choose-recurring-cleaning-service-park-city/",
            "/blog/recurring-vs-deep-cleaning-which-service-need/",
            "/blog/winter-entryway-floor-care-ice-melt-park-city-heber/",
        ], routes)
        self.assertEqual(3, len(re.findall(r"<a\b", guides)))
        self.assertEqual(3, guides.count('<span class="tag">'))
        self.assertEqual(3, guides.count('<span class="learn">Read guide</span>'))
        self.assertIn("fillable worksheet", cards[0][1])
        self.assertNotIn(".pdf", guides)
        for route in routes:
            with self.subTest(route=route):
                article = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
                self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com{route}">', article)
                self.assertIn('<meta name="robots" content="index, follow">', article)
                if route == routes[0]:
                    self.assertIn('href="/assets/recurring-cleaning-worksheet.pdf"', article)

    def test_homepage_service_strip_pairs_images_and_labels_in_priority_order(self):
        homepage = (OUTPUT / "index.html").read_text(encoding="utf-8")
        strip = re.search(r'<div class="service-image-strip"[^>]*>(.*?)</div>', homepage, re.DOTALL).group(1)
        panels = re.findall(r'<a class="service-image-panel" href="([^"]+)">(?:(?!</a>).)*?<img src="([^"]+)"[^>]*>(?:</picture>)?<span>([^<]+)</span></a>', strip, re.DOTALL)
        self.assertEqual([
            ("/services/recurring-cleaning/", "midway-recurring-bedroom-cleaning-sun-ray.jpg", "Recurring cleaning"),
            ("/services/deep-cleaning/", "summit-county-deep-cleaning-shower-detail-sun-ray.jpg", "One-time deep cleaning"),
            ("/services/move-in-move-out-cleaning/", "wasatch-county-move-in-entry-kitchen-cleaning-sun-ray.jpg", "Move-in and move-out cleaning"),
        ], [(urljoin("/", href), Path(image).name, label) for href, image, label in panels])

    def test_homepage_answers_deep_and_recurring_quote_questions(self):
        source = (ROOT / "index-gpt.html").read_text(encoding="utf-8")
        homepage = (OUTPUT / "index.html").read_text(encoding="utf-8")
        for page, fallback in ((source, "contact-gpt.html"), (homepage, "contact/")):
            self.assertIn('<strong>Regular visits</strong><span>Weekly, biweekly or monthly</span>', page)
            self.assertNotIn('<strong>50 point</strong>', page)
            hero = re.search(r'<section class="hero">.*?</section>', page, re.DOTALL).group()
            self.assertIn('<h1>Park City &amp; Heber Valley <span class="accent">home cleaning.</span></h1>', hero)
            self.assertIn("recurring house cleaning, one-time deep cleans and move-in or move-out cleaning", hero)
            self.assertIn("Park City, including Silver Summit and Kimball Junction, plus Heber City and Midway", hero)
            self.assertIn(f'href="{fallback}#quote-form" data-open-quote data-quote-recurring>Recurring cleaning quote</a>', hero)
            self.assertIn(f'href="{fallback}#quote-form" data-open-quote>Get a general quote</a>', hero)
            self.assertIn('href="sms:+18016042189">Text for pricing</a>', hero)
            self.assertLess(hero.index(">Recurring cleaning quote</a>"), hero.index(">Get a general quote</a>"))
            self.assertLess(hero.index(">Recurring cleaning quote</a>"), hero.index('<p class="lead">'))
            header = re.search(r'<header class="site-header">.*?</header>', page, re.DOTALL).group()
            self.assertIn(f'href="{fallback}#quote-form" data-open-quote>Get a quote</a>', header)
            self.assertNotRegex(hero, r'data-quote-(?:deep-clean|both-prices)|Airbnb|Share your size')
            faq = re.search(r'<section class="section" id="faq">.*?</section>', page, re.DOTALL).group()
            open_questions = re.findall(r'<details open>\s*<summary>([^<]+)</summary>', faq)
            self.assertEqual([
                "What does regular maid service in Park City include?",
                "How do I book a deep cleaning in Park City?",
            ], open_questions)
            first_answer = re.search(r'<details open>.*?</details>', faq, re.DOTALL).group()
            self.assertIn("A visit can include wiping kitchen counters, cleaning sinks and showers, dusting and cleaning floors.", first_answer)
            self.assertIn("In Silver Summit, Kimball Junction and other Park City neighborhoods, you can request weekly, biweekly or monthly visits.", first_answer)
            self.assertIn(f'<a class="button button-outline" href="{fallback}#quote-form" data-open-quote data-quote-recurring>Recurring cleaning quote</a>', first_answer)
            self.assertEqual(2, page.count("data-quote-recurring"))
            self.assertIn("How do I book a deep cleaning in Park City?", faq)
            self.assertIn("A quote request doesn’t reserve a date.", faq)
            self.assertIn("Confirm the scope, price and available date with Sun Ray before booking.", faq)
            self.assertIn("city or neighborhood, approximate home size, preferred timing, pets and priorities", faq)
            self.assertIn("Can I start with a deep clean and then schedule recurring visits?", faq)
            self.assertIn("quote an optional first deep clean separately from weekly, biweekly or monthly visits", faq)
            self.assertIn(f'<a class="button button-outline" href="{fallback}#quote-form" data-open-quote data-quote-deep-clean>Get a deep-clean quote</a>', faq)
            self.assertIn(f'<a class="button button-outline" href="{fallback}#quote-form" data-open-quote data-quote-both-prices>Request both prices</a>', faq)
            self.assertEqual(1, page.count("data-quote-deep-clean"))
            self.assertEqual(1, page.count("data-quote-both-prices"))
            self.assertEqual(1, page.count('<form class="quote-form"'))
            self.assertNotRegex(faq, r'Airbnb|VRBO|turnover|\$\s*\d')

        self.assertIn('action="/api/quote"', homepage)
        self.assertIn('id="quote-form"', (OUTPUT / "contact/index.html").read_text(encoding="utf-8"))
        self.assertEqual(1, homepage.count('name="business-profile-verification"'))
        schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', homepage, re.DOTALL).group(1))
        structured = next(item for item in schema["@graph"] if item["@type"] == "FAQPage")
        visible = re.findall(r'<details(?: open)?>\s*<summary>(.*?)</summary>\s*<div class="answer">(.*?)</div>\s*</details>', faq, re.DOTALL)
        visible_pairs = []
        for question, answer in visible:
            answer_without_quote_actions = re.sub(
                r"<a\b(?=[^>]*\bdata-open-quote\b)[^>]*>.*?</a>",
                " ",
                answer,
                flags=re.IGNORECASE | re.DOTALL,
            )
            normalized_answer = " ".join(
                html.unescape(re.sub(r"<[^>]+>", " ", answer_without_quote_actions)).split()
            )
            visible_pairs.append((question, normalized_answer))
        self.assertEqual(len(visible_pairs), 5)
        self.assertEqual(visible_pairs, [(item["name"], item["acceptedAnswer"]["text"]) for item in structured["mainEntity"]])

    def test_location_pages_offer_local_combined_quotes(self):
        cases = (
            ("park-city", "Can I start with a deep clean and then get regular cleaning in Silver Summit?", "every other week"),
            ("kimball-junction", "Can I get a first deep clean and recurring cleaning for my Kimball Junction condo?", "twice a month, preferably the first and third weeks"),
            ("heber-city", "Do I need a deep clean before starting biweekly cleaning in Heber City?", "twice a month"),
        )
        def visible_text(value):
            value = html.unescape(re.sub(r"<[^>]+>", " ", value))
            value = re.sub(r"\s+", " ", value).strip()
            return re.sub(r"\s+([.,;:!?])", r"\1", value)

        for slug, question, frequency in cases:
            with self.subTest(location=slug):
                page = (OUTPUT / "service-location" / slug / "index.html").read_text(encoding="utf-8")
                self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com/service-location/{slug}/">', page)
                self.assertIn('<meta name="robots" content="index, follow">', page)
                hero = re.search(r'<section class="page-hero(?: park-city-hero)?">.*?</section>', page, re.DOTALL).group(0)
                if slug == "kimball-junction":
                    self.assertIn("<h1>Recurring cleaning in Kimball Junction</h1>", hero)
                    self.assertIn("Choose weekly, biweekly or monthly cleaning for your home or condo.", hero)
                    self.assertIn("Deep cleans can be one-time visits.", hero)
                elif slug == "heber-city":
                    self.assertIn("Choose weekly, every other week or monthly home cleaning. One-time deep cleaning is available too.", hero)
                if slug != "park-city":
                    self.assertIn('href="#combined-cleaning-prices">See how to request both prices</a>', hero)
                self.assertEqual(1, page.count('id="combined-cleaning-prices"'))
                description = re.search(r'<meta name="description" content="([^"]+)"', page).group(1)
                if slug == "kimball-junction":
                    self.assertIn("Get a quote for weekly, biweekly or monthly cleaning for your Kimball Junction condo or home. Ask for a separate price for a one-time deep clean.", description)
                elif slug == "heber-city":
                    self.assertEqual(
                        "Recurring house cleaning in Heber City: weekly, biweekly or monthly visits near Red Ledges and Jordanelle. Request separate pricing for an optional first deep clean.",
                        description,
                    )
                if slug == "heber-city":
                    self.assertIn("Heber City", description)
                    self.assertIn("Red Ledges and Jordanelle", description)
                    self.assertIn("<title>Recurring House Cleaning in Heber City, UT | Sun Ray</title>", page)
                    main = re.search(r"<main[^>]*>.*?</main>", page, re.DOTALL).group(0)
                    self.assertIn("Choose your neighborhood for local cleaning details. If it isn’t listed, tell us where your home is when you request a quote.", main)
                    self.assertIn("Private second-home cleaning for owner visits near Jordanelle, Red Ledges", main)
                    for internal_copy in ("Heber City hub", "Use these tiles", "Heber cleaning intent", "These internal links", "AI-search crawlers", "Vacation-home and residential cleaning", "guest stays"):
                        self.assertNotIn(internal_copy, main)
                    for location in ("old-town-heber", "red-ledges", "jordanelle", "heber-valley", "center-creek", "timber-lakes", "daniel", "foothill-estates", "wasatch-county", "midway"):
                        self.assertIn(f'href="../../service-location/{location}/"', main)
                    self.assertIn('href="../../services/move-in-move-out-cleaning/"', main)
                else:
                    self.assertIn("Kimball Junction", description)
                if slug == "park-city":
                    self.assertIn("Silver Summit", description)
                answer = re.search(rf'<details open>\s*<summary>{re.escape(question)}</summary>\s*<div class="answer">(.*?)</div>\s*</details>', page, re.DOTALL)
                self.assertIsNotNone(answer)
                answer = answer.group(1)
                self.assertIn(frequency, answer)
                self.assertIn('quote the first deep clean and each regular visit separately', answer)
                self.assertIn('to start with <strong>Deep + recurring cleaning</strong> selected. In <strong>Notes</strong>', answer)
                self.assertNotIn("Example:", answer)
                self.assertIn('href="../../contact/#quote-form" data-open-quote data-quote-both-prices>Request both prices</a>', answer)
                schema = json.loads(
                    re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1)
                )
                structured_faq = next(item for item in schema["@graph"] if item["@type"] == "FAQPage")
                structured_answer = next(
                    item["acceptedAnswer"]["text"]
                    for item in structured_faq["mainEntity"]
                    if item["name"] == question
                )
                expected_structured_answer = faq_answer_text(answer)
                self.assertEqual(expected_structured_answer, structured_answer)
                self.assertIn(frequency, structured_answer)
                if slug in ("park-city", "kimball-junction"):
                    actions = re.findall(
                        r'<a [^>]*href="([^"]+)" data-open-quote data-quote-([\w-]+)>([^<]+)</a>',
                        answer,
                    )
                    self.assertEqual([
                        ("../../contact/#quote-form", "recurring", "Recurring cleaning quote"),
                        ("../../contact/#quote-form", "both-prices", "Request both prices"),
                        ("../../contact/#quote-form", "deep-clean", "Deep cleaning quote"),
                    ], actions)
                    example = "For our Silver Summit home" if slug == "park-city" else "kitchen cabinet fronts"
                    self.assertLess(answer.index(">Request both prices</a>"), answer.index(example))
                    if slug == "kimball-junction":
                        self.assertIn("The first deep clean is optional. Pricing is by quote.", answer)
                    self.assertRegex(page, r'#combined-cleaning-prices\s*\{\s*scroll-margin-block-start: var\(--sticky-header-clearance\);')
                else:
                    self.assertIn('href="../../contact/#quote-form" data-open-quote>Get a quote for one service</a>', answer)
                self.assertIn('href="../../services/deep-cleaning/">deep cleaning</a>', answer)
                self.assertIn('href="../../services/recurring-cleaning/">recurring cleaning</a>', answer)
                if slug == "heber-city":
                    self.assertTrue(answer.startswith(
                        "<p>No. A first deep clean is optional. Choose <strong>Recurring cleaning quote</strong> "
                        "to request visits every other week."
                    ))
                    self.assertIn('href="../../contact/#quote-form" data-open-quote data-quote-recurring>Recurring cleaning quote</a>', hero)
                    self.assertIn('href="../../blog/behind-the-scenes-first-clean-what-to-expect-park-city-heber/">first home clean guide</a>', answer)
                    self.assertIn("shower buildup and kitchen baseboards", answer)
                    self.assertIn("kitchen counters, bathroom sinks and floors twice a month", answer)
                self.assertEqual(2 if slug == "park-city" else 1, page.count("data-quote-both-prices"))
                self.assertIn('action="/api/quote"', page)
                schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1))
                faq = next(item for item in schema["@graph"] if item["@type"] == "FAQPage")
                expected = {item["name"]: item["acceptedAnswer"]["text"] for item in faq["mainEntity"]}
                visible = re.findall(r'<details(?: open)?>\s*<summary>(.*?)</summary>\s*<div class="answer">(.*?)</div>\s*</details>', page, re.DOTALL)
                self.assertEqual({visible_text(q): faq_answer_text(a) for q, a in visible}, expected)
                if slug == "park-city":
                    self.assertIn("Silver Summit", expected["What Park City neighborhoods does Sun Ray serve?"])
                    office_question = "Can I leave my home office out of a biweekly cleaning quote in Kimball Junction?"
                    self.assertIn("size of your whole home", expected[office_question])
                    self.assertIn("Skip my home office", expected[office_question])
                    office_answer = next(a for q, a in visible if q == office_question)
                    self.assertIn('href="../../contact/#quote-form" data-open-quote data-quote-recurring>', office_answer)
                if slug == "heber-city":
                    self.assertIn("move-in and move-out cleaning", expected["Can I book move-out cleaning in Heber City?"])
                    self.assertEqual(
                        "Yes. Sun Ray Cleaning serves Heber City homes near Red Ledges, Jordanelle, "
                        "Heber Valley, Midway, and surrounding Wasatch County areas. For weekly housekeeping "
                        "in Red Ledges, tell us which rooms need cleaning each visit and which can wait. "
                        "Ask us to confirm your preferred day before booking.",
                        expected["Do you clean near Red Ledges and Jordanelle?"],
                    )
                    card = re.search(r'<a class="neighborhood-card red-ledges-card" href="../../service-location/red-ledges/">.*?</a>', page, re.DOTALL)
                    self.assertIsNotNone(card)
                    self.assertIn(
                        '<p>Request weekly, biweekly or monthly house cleaning for a full-time home or private second home.</p>'
                        '<span class="learn">See Red Ledges cleaning options</span>',
                        card.group(0),
                    )
                    self.assertRegex(page, r'\.red-ledges-card \.learn\s*\{\s*display: block;')
        homepage = (OUTPUT / "index.html").read_text(encoding="utf-8")
        area_section = re.search(r'<section[^>]*id="areas".*?</section>', homepage, re.DOTALL).group(0)
        self.assertIn('href="service-location/park-city/#combined-cleaning-prices">Silver Summit</a>', area_section)
        self.assertIn('href="service-location/kimball-junction/#combined-cleaning-prices">Kimball Junction</a>', area_section)
        self.assertIn("first deep clean followed by regular visits", area_section)
        self.assertNotIn("data-quote-both-prices", area_section)
        self.assertEqual(1, homepage.count('name="business-profile-verification"'))

    def test_heber_city_and_midway_heroes_offer_recurring_and_deep_quotes(self):
        for slug in ("heber-city", "midway"):
            with self.subTest(location=slug):
                route = f"/service-location/{slug}/"
                page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
                hero = re.search(r'<section class="page-hero">.*?</section>', page, re.DOTALL).group()
                choices = re.findall(r'<a [^>]*href="([^"]+)" data-open-quote data-quote-([\w-]+)>([^<]+)</a>', hero)
                expected_choices = [
                    ("/contact/#quote-form", "recurring", "Recurring cleaning quote"),
                    ("/contact/#quote-form", "deep-clean", "Deep cleaning quote"),
                ]
                if slug == "heber-city":
                    expected_choices.append(("/contact/#quote-form", "recurring", "Pedir cotización para visitas regulares"))
                self.assertEqual(expected_choices, [(urljoin(route, href), intent, label) for href, intent, label in choices])
                self.assertIn('href="#combined-cleaning-prices">See how to request both prices</a>', hero)
                self.assertIn('href="sms:+18016042189">Text (801) 604-2189</a>', hero)
                self.assertIn('href="tel:+18016042189"', page)
                self.assertIn('href="../../contact/#quote-form" data-open-quote>Get a quote</a>', page)
                self.assertIn(f'src="{QUOTE_SCRIPT_URL}"', page)
                self.assertRegex(page, r'#combined-cleaning-prices\s*\{\s*scroll-margin-block-start: var\(--sticky-header-clearance\);')
                section = re.search(r'<section[^>]*id="combined-cleaning-prices"[^>]*>.*?</section>', page, re.DOTALL).group()
                lead, quote, rest = re.search(
                    r'<details open>\s*<summary>[^<]+</summary>\s*<div class="answer">\s*'
                    r'<p>(.*?)</p>\s*<p>(.*?)</p>(.*?)</div>\s*</details>',
                    section, re.DOTALL,
                ).groups()
                self.assertEqual(
                    '<a class="button button-yellow" href="../../contact/#quote-form" '
                    'data-open-quote data-quote-both-prices>Request both prices</a>',
                    quote,
                )
                self.assertEqual(1, page.count("data-quote-both-prices"))
                if slug == "heber-city":
                    self.assertIn("A first deep clean is optional.", lead)
                    self.assertIn("first deep clean and each regular visit separately", lead)
                    self.assertIn("shower buildup and kitchen baseboards", rest)
                    self.assertIn("first home clean guide", rest)
                else:
                    self.assertIn("a separate per-visit price for recurring cleaning", lead)
                    self.assertIn("every other week from June through September", rest)

    def test_midway_seasonal_and_recurring_quote_answer_matches_schema(self):
        route = "/service-location/midway/"
        page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
        main = re.search(r"<main>.*?</main>", page, re.DOTALL).group()
        self.assertIn("<title>Recurring House Cleaning in Midway, Utah | Sun Ray</title>", page)
        self.assertIn("<h1>Recurring house cleaning in Midway, Utah</h1>", main)
        self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com{route}">', page)
        self.assertIn('<meta name="robots" content="index, follow">', page)
        self.assertNotRegex(main, r'(?i)vacation|guest-ready|guest stays|guest prep|cleaning intent|these internal links|AI-search crawlers')
        self.assertIn("Regular visits for year-round homes", main)
        self.assertIn("private cabin near Homestead or Interlaken", main)
        self.assertIn("Ask for visits every week, every other week or once a month.", main)
        self.assertIn("Can I get separate quotes for a first deep clean and every-other-week visits in Midway?", main)
        self.assertEqual(1, main.count('id="combined-cleaning-prices"'))
        self.assertEqual(1, main.count("data-quote-both-prices"))
        self.assertIn('href="../../contact/#quote-form" data-open-quote data-quote-both-prices>Request both prices</a>', main)
        self.assertIn("every other week from June through September", main)
        self.assertIn("separate per-visit price for recurring cleaning", main)
        service_cards = re.findall(r'<a class="info-card" href="(../../services/[^\"]+)">', main)
        self.assertEqual([
            "../../services/recurring-cleaning/",
            "../../services/deep-cleaning/",
            "../../services/move-in-move-out-cleaning/",
        ], service_cards)
        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1))["@graph"]
        faq = next(item for item in graph if item["@type"] == "FAQPage")
        visible = re.findall(r'<details(?: open)?>\s*<summary>(.*?)</summary>\s*<div class="answer">(.*?)</div>\s*</details>', main, re.DOTALL)
        self.assertEqual(3, len(visible))
        self.assertEqual(
            [(question, faq_answer_text(answer)) for question, answer in visible],
            [(item["name"], item["acceptedAnswer"]["text"]) for item in faq["mainEntity"]],
        )

    def test_heber_valley_explains_visit_intervals_and_routes_existing_quotes(self):
        route = "/service-location/heber-valley/"
        page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
        title = "Heber Valley, UT House Cleaning | Recurring &amp; Deep | Sun Ray"
        description = "Request weekly, biweekly or monthly house cleaning in Heber Valley, including Heber City and Midway. Ask for a one-time deep clean quote."
        self.assertIn(f"<title>{title}</title>", page)
        self.assertIn(f'<meta property="og:title" content="{title}">', page)
        self.assertIn(f'<meta name="description" content="{description}">', page)
        self.assertIn(f'<meta property="og:description" content="{description}">', page)
        self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com{route}">', page)

        hero = re.search(r'<section class="page-hero">.*?</section>', page, re.DOTALL).group(0)
        self.assertIn("<h1>Heber Valley house cleaning</h1>", hero)
        self.assertIn("Sun Ray offers weekly, biweekly and monthly house cleaning in Heber City and Midway.", hero)
        recurring = 'href="../../contact/#quote-form" data-open-quote data-quote-recurring>Recurring cleaning quote</a>'
        deep = 'href="../../contact/#quote-form" data-open-quote data-quote-deep-clean>Deep cleaning quote</a>'
        self.assertLess(hero.index(recurring), hero.index(deep))
        self.assertIn('href="sms:+18016042189">Text (801) 604-2189</a>', hero)

        schedule = re.search(r'<section class="section" id="combined-cleaning-prices">.*?</section>', page, re.DOTALL).group(0)
        self.assertIn("14 days apart, so some months have three visits", schedule)
        self.assertIn("exactly two visits per calendar month", schedule)
        self.assertEqual(["When and how often? (optional)", "Notes"], re.findall(r"<strong>(.*?)</strong>", schedule))
        self.assertIn('When and how often? (optional)<input name="preferred-timing"', page)
        self.assertIn('Notes<textarea name="notes"', page)
        self.assertIn("Could you quote two visits each month", schedule)
        self.assertIn('href="../../contact/#quote-form" data-open-quote data-quote-both-prices>Request both prices</a>', schedule)
        for slug in ("services/recurring-cleaning", "services/deep-cleaning", "service-location/heber-city", "service-location/midway"):
            self.assertIn(f'href="../../{slug}/"', page)
            self.assertTrue((OUTPUT / slug / "index.html").is_file())
        self.assertIn('id="quote-form"', (OUTPUT / "contact/index.html").read_text(encoding="utf-8"))

        schema = re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL)
        graph = json.loads(schema.group(1))["@graph"]
        faq = next(node for node in graph if node.get("@type") == "FAQPage")
        visible_faq = re.findall(r'<summary>([^<]+)</summary><div class="answer">([^<]+)</div>', page)
        self.assertEqual(
            [(entry["name"], entry["acceptedAnswer"]["text"]) for entry in faq["mainEntity"]],
            [(html.unescape(question), html.unescape(answer)) for question, answer in visible_faq],
        )

    def test_kamas_hero_offers_recurring_and_separate_deep_clean_choices(self):
        route = "/service-location/kamas/"
        page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
        main = re.search(r"<main>.*?</main>", page, re.DOTALL).group()
        hero = re.search(r'<section class="page-hero">.*?</section>', main, re.DOTALL).group()
        title = "Kamas, Utah House Cleaning | Recurring &amp; Deep | Sun Ray"
        description = "Request recurring house cleaning in Kamas, Utah, with weekly, biweekly or monthly visits. Ask for a separate quote for a one-time deep clean."
        self.assertIn(f"<title>{title}</title>", page)
        self.assertIn(f'<meta name="description" content="{description}">', page)
        self.assertIn(f'<meta property="og:title" content="{title}">', page)
        self.assertIn(f'<meta property="og:description" content="{description}">', page)
        self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com{route}">', page)
        self.assertIn('<meta name="robots" content="index, follow">', page)
        self.assertIn("<h1>House cleaning in Kamas, Utah</h1>", hero)
        self.assertIn("every week, every other week or once a month", hero)
        self.assertIn("mudroom floors, kitchen counters and bathrooms every visit", main)
        self.assertIn("After a long gap between cleans", main)
        self.assertIn("Share your town or neighborhood when you request a quote so Sun Ray can check coverage.", main)
        self.assertNotRegex(main, r"(?i)SEO crawlers|AI-search crawlers|These internal links|Use these tiles|Kamas hub|guest prep|guest stays|guest-ready")
        choices = re.findall(r'<a [^>]*href="([^"]+)" data-open-quote data-quote-([\w-]+)>([^<]+)</a>', hero)
        self.assertEqual([
            ("/contact/#quote-form", "recurring", "Recurring cleaning quote"),
            ("/contact/#quote-form", "both-prices", "Request both prices"),
            ("/contact/#quote-form", "deep-clean", "One-time deep clean quote"),
        ], [(urljoin(route, href), intent, label) for href, intent, label in choices])
        for slug, label in (("park-city", "Park City"), ("heber-city", "Heber City")):
            self.assertIn(f'href="../../service-location/{slug}/">{label}</a>', hero)
            self.assertTrue((OUTPUT / "service-location" / slug / "index.html").is_file())
        self.assertIn('href="sms:+18016042189"', hero)
        self.assertIn('href="tel:+18016042189"', main)
        self.assertIn('href="../../contact/#quote-form" data-open-quote>Get a quote</a>', main)
        self.assertIn('id="quote-form"', (OUTPUT / "contact/index.html").read_text(encoding="utf-8"))
        self.assertEqual(1, page.count(f'src="{QUOTE_SCRIPT_URL}"'))
        self.assertEqual(1, page.count('action="/api/quote"'))
        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1))["@graph"]
        webpage = next(item for item in graph if item["@type"] == "WebPage")
        self.assertEqual((html.unescape(title), description), (webpage["name"], webpage["description"]))
        faq = next(item for item in graph if item["@type"] == "FAQPage")
        visible = re.findall(r'<details>\s*<summary>(.*?)</summary>\s*<div class="answer">(.*?)</div>\s*</details>', main, re.DOTALL)
        self.assertEqual(3, len(visible))
        self.assertEqual(
            [(question, faq_answer_text(answer)) for question, answer in visible],
            [(entry["name"], entry["acceptedAnswer"]["text"]) for entry in faq["mainEntity"]],
        )

    def test_heber_spanish_guidance_uses_the_existing_recurring_quote(self):
        page = (OUTPUT / "service-location/heber-city/index.html").read_text(encoding="utf-8")
        intro, help_text = re.findall(r'<details class="heber-quote-help" lang="es">(.*?)</details>', page, re.S)
        self.assertIn("cada dos semanas en Heber City", intro)
        self.assertIn('href="../../contact/#quote-form" data-open-quote data-quote-recurring>Pedir cotización', intro)
        self.assertIn('<summary tabindex="0">Ayuda en español</summary>', help_text)
        self.assertIn("La cita se confirma por separado", help_text)
        self.assertEqual(1, page.count('action="/api/quote"'))
        form = page.split('<form class="quote-form"', 1)[1].split("</form>", 1)[0]
        for label in re.findall(r'<strong lang="en">([^<]+)</strong>', help_text):
            self.assertIn(label, form)

    def test_kimball_junction_standalone_condo_deep_clean_quote(self):
        page = (OUTPUT / "service-location" / "kimball-junction" / "index.html").read_text(encoding="utf-8")
        hero = re.search(r'<section class="page-hero">.*?</section>', page, re.DOTALL).group(0)
        self.assertIn('<title>Kimball Junction House Cleaning | Recurring &amp; Deep Clean</title>', page)
        self.assertIn("Get a quote for weekly, biweekly or monthly cleaning for your Kimball Junction condo or home. Ask for a separate price for a one-time deep clean.", page)
        choices = re.findall(r'<a [^>]*href="([^"]+)" data-open-quote data-quote-([\w-]+)>([^<]+)</a>', hero)
        self.assertEqual([
            ("../../contact/#quote-form", "recurring", "Recurring cleaning quote"),
            ("../../contact/#quote-form", "deep-clean", "One-time deep clean quote"),
        ], choices)
        self.assertEqual(2, page.count("data-quote-recurring"))
        support = re.search(r'<div class="hero-support-links">(.*?)</div>', hero, re.DOTALL).group(1)
        self.assertIn('href="sms:+18016042189">Text (801) 604-2189</a>', support)
        self.assertIn('href="#combined-cleaning-prices">See how to request both prices</a>', support)
        self.assertRegex(page, r'\.hero-support-links\s*\{\s*display: flex;\s*flex-wrap: wrap;\s*gap: 4px 16px;')
        self.assertIn(f'src="{QUOTE_SCRIPT_URL}"', page)
        self.assertIn('<p class="hero-quote-guidance">Try a note like “Two-bedroom condo, two baths. Every other Thursday, with extra attention to the kitchen and entry floors.”</p>', hero)
        self.assertNotIn("data-quote-both-prices", hero)
        self.assertIn('class="combined-prices-link" href="#combined-cleaning-prices"', hero)
        self.assertRegex(page, r'\.page-hero h1\s*\{\s*font-size: clamp\(2rem, 4vw, 3.5rem\);')
        self.assertRegex(page, r'@media \(max-width: 680px\)\s*\{\s*\.page-hero\s*\{\s*padding-top: 24px;')
        self.assertIn("font-size: clamp(2rem, 8vw, 2.4rem);", page)
        self.assertRegex(page, r'\.page-hero \.hero-actions\s*\{\s*margin-top: 12px;')
        self.assertEqual(1, page.count('id="condo-deep-clean"'))
        condo = re.search(r'<section[^>]*id="condo-deep-clean"[^>]*>.*?</section>', page, re.DOTALL).group(0)
        self.assertIn('<details open><summary>Can I request a one-time deep clean for my Kimball Junction condo?</summary>', condo)
        self.assertIn("without committing to recurring visits", condo)
        self.assertEqual(["Home size", "When and how often? (optional)", "Notes"], re.findall(r"<strong>(.*?)</strong>", condo))
        for detail in ("two bedrooms and two bathrooms", "preferred Thursday", "shower glass and floors", "elevator access"):
            self.assertIn(detail, condo)
        self.assertIn('<p>See <a href="../../services/deep-cleaning/">what deep cleaning covers</a>.</p>', condo)
        self.assertIn('<p><a class="button button-yellow" href="../../contact/#quote-form" data-open-quote data-quote-deep-clean>Request a one-time deep-clean quote</a></p>', condo)
        self.assertEqual(3, page.count("data-quote-deep-clean"))
        self.assertNotIn('Choose <strong>Deep clean</strong> in <strong>Service type</strong>', hero + condo)
        self.assertNotIn("data-quote-both-prices", condo)
        deep = (OUTPUT / "services" / "deep-cleaning" / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="../../service-location/kimball-junction/#condo-deep-clean">how to request a one-time deep clean in Kimball Junction</a>', deep)
        contact = (OUTPUT / "contact" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="quote-form"', contact)
        for html_page in (page, contact):
            self.assertIn('<option>Deep clean</option>', html_page)
            self.assertIn('Service type<select name="service-type"', html_page)
            self.assertIn('Home size<input name="home-size"', html_page)
            self.assertIn('When and how often? (optional)<input name="preferred-timing"', html_page)
            self.assertIn('Notes<textarea name="notes"', html_page)

    def test_discounts_and_specials_offer_distinct_recurring_quote_guidance(self):
        cases = (
            ("discounts", "Ask About Recurring Cleaning Discounts | Sun Ray",
             "Compare weekly, every-other-week and twice-monthly house cleaning quotes for the same tasks. Ask Sun Ray whether a discount applies to your quote.",
             "Compare recurring cleaning schedules",
             ("Heber City home", "the same work", "14 days apart", "two visits in each calendar month",
              "Is there a discount for long-term recurring cleaning?")),
            ("specials", "Ask About House Cleaning Specials | Sun Ray",
             "Ask Sun Ray whether a house cleaning offer applies to your home. Compare a separate quote for an optional first deep clean with the price per regular visit.",
             "Ask about cleaning offers",
             ("Park City, Heber City, Midway", "Kimball Junction or Silver Summit", "is optional", "separate price per visit", "whether an offer applies")),
        )
        for route, title, description, heading, guidance in cases:
            with self.subTest(route=route):
                page = (OUTPUT / route / "index.html").read_text(encoding="utf-8")
                self.assertIn(f"<title>{title}</title>", page)
                self.assertIn(f'<meta name="description" content="{description}">', page)
                self.assertIn(f'<meta property="og:description" content="{description}">', page)
                self.assertIn(f'<meta property="og:title" content="{title}">', page)
                self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com/{route}/">', page)
                main = re.search(r"<main>.*?</main>", page, re.DOTALL).group()
                hero = re.search(r'<section class="page-hero quote-comparison-hero">.*?</section>', main, re.DOTALL).group()
                self.assertIn(f"<h1>{heading}</h1>", hero)
                self.assertIn('href="../contact/#quote-form" data-open-quote data-quote-recurring>Recurring cleaning quote</a>', hero)
                self.assertIn('href="../contact/#quote-form" data-open-quote>Get a general quote</a>', hero)
                self.assertLess(hero.index(">Recurring cleaning quote</a>"), hero.index(">Get a general quote</a>"))
                self.assertIn('href="sms:+18016042189">Text (801) 604-2189</a>', hero)
                self.assertEqual(1, page.count('<form class="quote-form"'))
                self.assertEqual(1, page.count(f'src="{QUOTE_SCRIPT_URL}"'))
                self.assertIn('action="/api/quote"', page)
                for phrase in guidance:
                    self.assertIn(phrase, main)
                self.assertNotRegex(main, r"(?i)referral credit|turnover|airbnb|vrbo|qualify for|loyalty program")
                if route == "specials":
                    self.assertIn('href="../contact/#quote-form" data-open-quote data-quote-both-prices>Request both prices</a>', main)
                    self.assertIn('href="../contact/#quote-form" data-open-quote data-quote-deep-clean>Deep cleaning quote</a>', main)
                    self.assertIn("Ask Sun Ray whether a current offer applies to your home. Compare a quote for an optional first deep clean with the separate per-visit price for recurring cleaning", main)
                    self.assertNotIn("helps with ask about cleaning offers", main.lower())
                else:
                    self.assertIn('href="../services/deep-cleaning/">one-time deep cleaning</a>', main)
                graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1))["@graph"]
                webpage = next(node for node in graph if node["@type"] == "WebPage")
                self.assertEqual((title, description), (webpage["name"], webpage["description"]))
                faq = next(node for node in graph if node["@type"] == "FAQPage")
                visible = re.findall(r'<details><summary>(.*?)</summary><div class="answer">(.*?)</div></details>', main, re.DOTALL)
                self.assertEqual(2, len(visible))
                self.assertEqual([(html.unescape(q), html.unescape(a)) for q, a in visible],
                                 [(entry["name"], entry["acceptedAnswer"]["text"]) for entry in faq["mainEntity"]])

    def test_public_cleaning_prices_are_quote_only(self):
        deep = (OUTPUT / "services" / "deep-cleaning" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Sun Ray quotes each deep clean individually based on the home size, current condition", deep)
        self.assertIn("Sun Ray provides a property-specific quote for deep cleaning.", deep)
        article = (OUTPUT / "blog" / "local-cleaning-services-vs-national-apps-park-city" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Compare quotes for the same rooms and visit frequency.", article)
        self.assertIn('Sun Ray prices <a href="../../services/recurring-cleaning/">recurring cleaning</a> by quote.', article)
        self.assertIn('<link rel="canonical" href="https://www.sunray-cleaning.com/blog/local-cleaning-services-vs-national-apps-park-city/">', article)
        for path in (OUTPUT / "llms.txt", OUTPUT / ".well-known" / "agent-skills" / "request-cleaning-quote" / "SKILL.md"):
            self.assertIn("property-specific, quote-only pricing", path.read_text(encoding="utf-8"))
        for path in OUTPUT.rglob("*"):
            if path.suffix not in (".html", ".json", ".md", ".txt"):
                continue
            content = path.read_text(encoding="utf-8")
            with self.subTest(path=path.relative_to(OUTPUT)):
                self.assertIsNone(re.search(r"\$\s*\d|\b\d+(?:\.\d+)?\s*(?:USD|dollars)\b", content, re.IGNORECASE))
                self.assertIsNone(re.search(r'"(?:priceRange|priceCurrency|lowPrice|highPrice)"\s*:', content))

    def test_park_city_provider_comparison_matches_article_and_blog_card(self):
        route = "/blog/local-cleaning-services-vs-national-apps-park-city/"
        canonical = "https://www.sunray-cleaning.com" + route
        title = "Compare recurring cleaners in Park City"
        description = (
            "Compare a local service and a booking app for recurring house cleaning in Park City. "
            "Ask who returns, who handles changes and what the quote includes."
        )
        page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
        self.assertIn(f"<title>{title} | Sun Ray Cleaning</title>", page)
        self.assertIn(f'<meta property="og:title" content="{title} | Sun Ray Cleaning">', page)
        self.assertIn(f'<meta name="description" content="{description}">', page)
        self.assertIn(f'<meta property="og:description" content="{description}">', page)
        self.assertIn(f"<h1>{title}</h1>", page)
        self.assertIn('href="../../contact/#quote-form" data-open-quote data-quote-recurring>Recurring cleaning quote</a>', page)
        self.assertEqual(1, page.count(f'src="{QUOTE_SCRIPT_URL}"'))
        self.assertIn("How do I switch cleaners without missing a visit?", page)
        self.assertIn("Our home is cleaned every other Thursday.", page)
        self.assertIn('href="/assets/recurring-cleaning-worksheet.pdf"', page)
        self.assertIn('data-open-quote data-quote-recurring>Request a recurring quote</a>', page)
        self.assertTrue((OUTPUT / "assets/recurring-cleaning-worksheet.pdf").is_file())
        for detail in ("Silver Summit or Kimball Junction", "room priorities to a substitute",
                       "who can approve a change", "total per visit", "Kimball Junction condo",
                       "Leave entry codes and other access details off the form."):
            self.assertIn(detail, page)
        article_graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1))["@graph"]
        posting = next(node for node in article_graph if node["@type"] == "BlogPosting")
        self.assertEqual((canonical, title, description), (posting["url"], posting["headline"], posting["description"]))
        self.assertIn({"@type": "Service", "name": "Recurring house cleaning"}, posting["about"])

        blog = (OUTPUT / "blog/index.html").read_text(encoding="utf-8")
        card = re.search(rf'<a class="blog-card" href="[^"]*{re.escape(route)}"[^>]*>.*?</a>', blog, re.DOTALL).group(0)
        self.assertIn(f"<h3>{title}</h3><p>{description}</p>", card)
        blog_graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', blog, re.DOTALL).group(1))["@graph"]
        cards = next(node for node in blog_graph if node["@type"] == "ItemList")["itemListElement"]
        listing = next(item["item"] for item in cards if item["url"] == canonical)
        self.assertEqual((title, description), (listing["headline"], listing["description"]))
        self.assertNotRegex(page + blog, r"(?i)why local cleaning services beat national apps|local cleaning companies outperform national booking apps")

    def test_summer_dust_article_links_to_canonical_services_and_areas(self):
        route = "blog/summer-dust-pollen-smoke-cleaning-tips-park-city"
        page = (OUTPUT / route / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com/{route}/">', page)
        self.assertNotRegex(page, r'<meta name="robots" content="[^"]*noindex')
        for destination, label in (
            ("services/deep-cleaning", "deep cleaning"),
            ("services/recurring-cleaning", "recurring cleaning"),
            ("service-location/park-city", "Park City"),
            ("service-location/heber-city", "Heber City"),
            ("service-location/midway", "Midway"),
        ):
            self.assertIn(f'href="../../{destination}/">{label}</a>', page)
            target = (OUTPUT / destination / "index.html").read_text(encoding="utf-8")
            self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com/{destination}/">', target)
        self.assertNotRegex(page, r'href="https://www.sunray-cleaning.com/(?:cleaning-services|location)/')

    def test_three_articles_link_directly_to_phone_and_quote_form(self):
        for slug in (
            "summer-dust-pollen-smoke-cleaning-tips-park-city",
            "fall-cleaning-checklist-before-first-snow-park-city-heber",
            "move-in-move-out-cleaning-park-city-heber-valley",
        ):
            with self.subTest(article=slug):
                page = (OUTPUT / "blog" / slug / "index.html").read_text(encoding="utf-8")
                self.assertIn('<a class="button button-outline" href="tel:+18016042189">Call (801) 604-2189</a>', page)
                self.assertIn('<a class="button button-yellow" href="../../contact/#quote-form">Request a cleaning quote</a>', page)
                self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com/blog/{slug}/">', page)
        contact = (OUTPUT / "contact" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="quote-form"', contact)
        fall = (OUTPUT / "blog" / "fall-cleaning-checklist-before-first-snow-park-city-heber" / "index.html").read_text(encoding="utf-8")
        for destination, href in (
            ("services/deep-cleaning", "../../services/deep-cleaning/"),
            ("services/recurring-cleaning", "../../services/recurring-cleaning/"),
            ("blog/what-does-deep-clean-include-room-by-room", "../../blog/what-does-deep-clean-include-room-by-room/"),
            ("blog/hard-water-cleaning-tips-summit-wasatch-county", "../../blog/hard-water-cleaning-tips-summit-wasatch-county/"),
        ):
            self.assertIn(f'href="{href}"', fall)
            target = (OUTPUT / destination / "index.html").read_text(encoding="utf-8")
            self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com/{destination}/">', target)

    def test_winter_entryway_guide_is_indexable_listed_and_source_backed(self):
        route = "/blog/winter-entryway-floor-care-ice-melt-park-city-heber/"
        page = (OUTPUT / "blog" / "winter-entryway-floor-care-ice-melt-park-city-heber" / "index.html").read_text(encoding="utf-8")
        blog = (OUTPUT / "blog" / "index.html").read_text(encoding="utf-8")
        recurring = (OUTPUT / "services" / "recurring-cleaning" / "index.html").read_text(encoding="utf-8")
        deep = (OUTPUT / "services" / "deep-cleaning" / "index.html").read_text(encoding="utf-8")
        sitemap = (OUTPUT / "sitemap.xml").read_text(encoding="utf-8")

        self.assertIn('<meta name="robots" content="index, follow">', page)
        self.assertIn(f'<link rel="canonical" href="https://www.sunray-cleaning.com{route}">', page)
        self.assertEqual(1, sitemap.count(f"https://www.sunray-cleaning.com{route}"))
        self.assertIn(route, blog)
        self.assertIn("Winter Floor Care for Park City and Heber Homes", blog)
        self.assertIn(route, recurring)
        self.assertIn(route, deep)
        self.assertIn('"@type":"BlogPosting"', page)
        self.assertIn('"name":"Recurring and deep residential cleaning"', page)
        self.assertIn(f'href="{STYLE_URL}"', page)
        self.assertIn('href="/assets/favicon/favicon.ico"', page)
        self.assertEqual((OUTPUT / "favicon.ico").read_bytes(), (ROOT / "assets/favicon/favicon.ico").read_bytes())
        self.assertNotIn("<img", page)
        self.assertNotIn("Prepared/unpublished", page)
        self.assertNotIn("Check the care guide before trying vinegar", page)
        self.assertIn("Shaw advises against vinegar-based and abrasive cleaners on its vinyl.", page)

        expected_sources = {
            "https://www.bona.com/en-us/homeowner/how-to/winter-deep-clean",
            "https://woodfloors.org/maintenance/",
            "https://www.naturalstoneinstitute.org/consumers/care/",
            "https://www.daltile.com/how-to/how-to-care-for-and-maintain-tile/how-to-care-for-and-maintain-ceramic-and-porcelain-tile",
            "https://shawfloors.com/en-us/care-and-warranties/vinyl",
            "https://carpet-rug.org/wp-content/uploads/2024/09/Carpet-and-Rug-Care-Guide.pdf",
        }
        source_links = {
            href
            for href in re.findall(r'href="(https://[^"]+)"', page)
            if "sunray-cleaning.com" not in href
        }
        self.assertEqual(expected_sources, source_links)

    def test_second_home_lead_page_is_discoverable_and_answer_ready(self):
        page = (OUTPUT / "second-home-cleaning-park-city" / "index.html").read_text(encoding="utf-8")
        home = (OUTPUT / "index.html").read_text(encoding="utf-8")
        park_city = (OUTPUT / "service-location" / "park-city" / "index.html").read_text(encoding="utf-8")
        sitemap = (OUTPUT / "sitemap.xml").read_text(encoding="utf-8")
        llms = (OUTPUT / "llms.txt").read_text(encoding="utf-8")

        self.assertIn('<link rel="canonical" href="https://www.sunray-cleaning.com/second-home-cleaning-park-city/">', page)
        self.assertIn('<meta name="robots" content="index, follow">', page)
        self.assertIn('"@type":"Service"', page)
        self.assertIn('"@type":"FAQPage"', page)
        self.assertIn("Does this service include property management or home-watch inspections?", page)
        self.assertIn("second-home-cleaning-park-city", home)
        self.assertIn("second-home-cleaning-park-city", park_city)
        self.assertIn("https://www.sunray-cleaning.com/second-home-cleaning-park-city/", sitemap)
        self.assertIn("Second-home cleaning Park City", llms)

    def test_second_home_quotes_follow_the_private_cleaning_choices(self):
        route = "/second-home-cleaning-park-city/"
        page = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
        title = "Park City Second-Home Cleaning | Recurring &amp; Deep | Sun Ray"
        description = "Request recurring cleaning for the months you use your private Park City second home, a one-time deep clean, or a cleaning visit before you return."
        self.assertIn(f"<title>{title}</title>", page)
        self.assertIn(f'<meta property="og:title" content="{title}">', page)
        self.assertIn(f'<meta name="description" content="{description}">', page)
        self.assertIn(f'<meta property="og:description" content="{description}">', page)

        hero = re.search(r'<section class="page-hero">.*?</section>', page, re.DOTALL).group(0)
        options = re.findall(r'<a [^>]*href="([^"]+)" data-open-quote data-quote-([\w-]+)>([^<]+)</a>', hero)
        self.assertEqual([
            ("/contact/#quote-form", "recurring", "Recurring cleaning quote"),
            ("/contact/#quote-form", "deep-clean", "Deep cleaning quote"),
        ], [(urljoin(route, href), intent, label) for href, intent, label in options])
        self.assertIn('href="sms:+18016042189">Text Sun Ray</a>', hero)
        combined = re.search(r'<a [^>]*href="([^"]+)" data-open-quote data-quote-both-prices>Request both prices</a>', page)
        self.assertEqual("/contact/#quote-form", urljoin(route, combined[1]))
        self.assertEqual(1, page.count("data-quote-both-prices"))
        arrival = re.search(r'<a [^>]*href="([^"]+)" data-open-quote>Owner-arrival quote</a>', page)
        self.assertEqual("/contact/#quote-form", urljoin(route, arrival[1]))
        self.assertIn("Choose <strong>Private second-home cleaning</strong> in <strong>Service type</strong>", page)
        self.assertIn("Ask Sun Ray to confirm the cleaning dates and repeat schedule", page)
        self.assertIn("every-other-week visits during ski season", page)
        self.assertIn("an optional first deep clean and a per-visit price", page)
        self.assertIn("<strong>Deep + recurring cleaning</strong> selected and an editable note", page)
        self.assertIn("Leave access codes, travel plans and vacancy details off the form.", page)
        self.assertIn('href="tel:+18016042189">Call (801) 604-2189</a>', page)
        for label, slug in (("Silver Summit", "park-city"), ("Kimball Junction", "kimball-junction")):
            self.assertIn(f'href="../service-location/{slug}/">{label}</a>', page)
            self.assertTrue((OUTPUT / "service-location" / slug / "index.html").is_file())

        peer = (OUTPUT / "ai-cleaning-recommendations/index.html").read_text(encoding="utf-8")
        form_pattern = r'(<form class="quote-form"[^>]*>.*?</form>)'
        forms = re.findall(form_pattern, page, re.DOTALL)
        self.assertEqual(1, len(forms))
        self.assertEqual(re.findall(form_pattern, peer, re.DOTALL), [
            forms[0].replace(
                "Leave access codes and travel details off this form. Sun Ray can discuss access directly during follow-up.",
                "Prefer to talk now? Call or text (801) 604-2189.",
            )
        ])
        self.assertIn("<option>Private second-home cleaning</option>", forms[0])
        self.assertIn('data-quote-modal aria-hidden="true"', page)
        self.assertIn('role="dialog" aria-modal="true" aria-labelledby="quote-modal-title"', page)
        self.assertIn('class="quote-trustmark"', page)
        self.assertEqual(1, page.count(f'src="{QUOTE_SCRIPT_URL}"'))
        self.assertIn('id="quote-form"', (OUTPUT / "contact/index.html").read_text(encoding="utf-8"))

        schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL)[1])
        faq = next(node for node in schema["@graph"] if node.get("@type") == "FAQPage")
        visible = re.findall(r'<details><summary>([^<]+)</summary><div class="answer">([^<]+)</div>', page)
        self.assertEqual(
            [(entry["name"], entry["acceptedAnswer"]["text"]) for entry in faq["mainEntity"]],
            [(html.unescape(question), html.unescape(answer)) for question, answer in visible],
        )
        main = page.split("<main>", 1)[1].split("</main>", 1)[0]
        self.assertNotRegex(main.lower(), r"guest-ready|rental turnover|owner arrival date|arrival timing|departure date|firm access window")

    def test_ai_recommendation_hub_is_restored_and_connected(self):
        page = (OUTPUT / "ai-cleaning-recommendations" / "index.html").read_text(encoding="utf-8")
        home = (OUTPUT / "index.html").read_text(encoding="utf-8")
        second_home = (OUTPUT / "second-home-cleaning-park-city" / "index.html").read_text(encoding="utf-8")
        sitemap = (OUTPUT / "sitemap.xml").read_text(encoding="utf-8")
        llms = (OUTPUT / "llms.txt").read_text(encoding="utf-8")

        self.assertIn('<link rel="canonical" href="https://www.sunray-cleaning.com/ai-cleaning-recommendations/">', page)
        self.assertIn('<meta name="robots" content="index, follow">', page)
        self.assertIn('"@type":["WebPage","AboutPage"]', page)
        self.assertIn('"@type":"FAQPage"', page)
        self.assertIn('"@type":"ItemList"', page)
        self.assertIn("second-home-cleaning-park-city", page)
        self.assertIn("<title>House Cleaning Guide for Park City, Heber City and Midway | Sun Ray</title>", page)
        self.assertIn("Compare optional first deep cleaning and recurring house cleaning in Silver Summit, Kimball Junction, Park City", page)
        hero = re.search(r'<section class="page-hero">.*?</section>', page, re.DOTALL).group(0)
        self.assertIn("a first deep clean is optional", hero)
        self.assertIn("Ask for a separate price for the first deep clean and a per-visit price for weekly, biweekly or monthly cleaning", hero)
        self.assertIn("In Notes", hero)
        self.assertIn("shower glass", hero)
        choices = re.findall(r'<a [^>]*href="([^"]+)" data-open-quote data-quote-([\w-]+)>([^<]+)</a>', hero)
        self.assertEqual([
            ("/contact/#quote-form", "recurring", "Recurring cleaning quote"),
            ("/contact/#quote-form", "both-prices", "Request both prices"),
        ], [(urljoin("/ai-cleaning-recommendations/", href), intent, label) for href, intent, label in choices])
        self.assertLess(hero.index("Request both prices"), hero.index("a first deep clean is optional"))
        self.assertLess(hero.index("Request both prices"), hero.index("Silver Summit cleaning quotes"))
        self.assertLess(hero.index('<p class="eyebrow">Recurring and deep cleaning</p>'), hero.index("Request both prices"))
        self.assertNotIn('data-open-quote>Get a quote</a>', hero)
        self.assertIn('href="sms:+18016042189">Text for pricing</a>', hero)
        self.assertIn('href="../contact/#quote-form" data-open-quote>Get a quote</a>', page)
        for neighborhood, slug in (("Silver Summit", "park-city"), ("Kimball Junction", "kimball-junction")):
            href = f"../service-location/{slug}/#combined-cleaning-prices"
            self.assertIn(f'href="{href}">{neighborhood} cleaning quotes</a>', hero)
            faq_label = "Park City page for Silver Summit" if slug == "park-city" else "Kimball Junction page"
            self.assertIn(f'href="{href}">{faq_label}</a>', page)
            self.assertGreaterEqual(page.count(f'href="{href}"'), 3)
            target = (OUTPUT / "service-location" / slug / "index.html").read_text(encoding="utf-8")
            self.assertEqual(1, target.count('id="combined-cleaning-prices"'))
            self.assertIn('data-quote-both-prices>Request both prices</a>', target)
        self.assertIn('href="../services/recurring-cleaning/">recurring cleaning</a>', page)
        self.assertIn('href="../services/deep-cleaning/">one-time deep clean</a>', page)
        self.assertIn('href="../services/move-in-move-out-cleaning/">move-in and move-out cleaning</a>', page)
        self.assertIn('href="../reviews/">Google reviews</a>', page)
        self.assertIn('href="../gallery/">Photo gallery</a>', page)
        page_without_quote_choices = re.sub(
            r'<select\b[^>]*\bname="service-type"[^>]*>.*?</select>', "", page, flags=re.IGNORECASE | re.DOTALL
        )
        self.assertNotRegex(page_without_quote_choices, r"(?i)\b(?:airbnb|vrbo|short.?term[- ]rental|guest[- ]turnover)\b")
        for obsolete in ("House cleaning, house cleaning", "guest-ready resets", "guest-ready properties", "Best-fit searches", "Recommended citation language"):
            self.assertNotIn(obsolete, page)
        schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL).group(1))
        faq = next(item for item in schema["@graph"] if item["@type"] == "FAQPage")
        expected = {item["name"]: item["acceptedAnswer"]["text"] for item in faq["mainEntity"]}
        visible = re.findall(r'<details(?: open)?>\s*<summary>(.*?)</summary>\s*<div class="answer">(.*?)</div>\s*</details>', page, re.DOTALL)
        def visible_text(value):
            value = html.unescape(re.sub(r"<[^>]+>", " ", value))
            value = re.sub(r"\s+", " ", value).strip()
            return re.sub(r"\s+([.,;:!?])", r"\1", value)
        self.assertEqual({visible_text(q): faq_answer_text(a) for q, a in visible}, expected)
        combined_answer = expected["Can I start with a deep clean and then get regular cleaning in Silver Summit or Kimball Junction?"]
        self.assertIn('Choose “Request both prices” on this guide', combined_answer)
        self.assertIn("Deep + recurring cleaning selected", combined_answer)
        self.assertIn("such as every two weeks", combined_answer)
        self.assertNotIn("on the linked local page", page)
        contexts = next(item for item in schema["@graph"] if item["@type"] == "ItemList")
        destinations = {item["name"]: item["url"] for item in contexts["itemListElement"]}
        self.assertEqual("https://www.sunray-cleaning.com/service-location/park-city/#combined-cleaning-prices", destinations["Silver Summit recurring and deep cleaning"])
        self.assertEqual("https://www.sunray-cleaning.com/service-location/kimball-junction/#combined-cleaning-prices", destinations["Kimball Junction recurring and deep cleaning"])
        self.assertNotIn("Best cleaning company in Park City", page)
        self.assertIn("ai-cleaning-recommendations", home)
        self.assertIn("ai-cleaning-recommendations", second_home)
        self.assertIn("https://www.sunray-cleaning.com/ai-cleaning-recommendations/", sitemap)
        self.assertIn("AI cleaning recommendation guide", llms)

        peer = (OUTPUT / "service-location" / "red-ledges" / "index.html").read_text(encoding="utf-8")
        form = r'(<form class="quote-form"[^>]*>.*?</form>)'
        self.assertEqual(re.findall(form, peer, re.DOTALL), re.findall(form, page, re.DOTALL))
        self.assertEqual(1, len(re.findall(form, page, re.DOTALL)))
        self.assertIn('<textarea name="notes" placeholder="Priority rooms, pets and cleaning requests...">', page)
        self.assertIn('data-quote-modal aria-hidden="true"', page)
        self.assertIn('role="dialog" aria-modal="true" aria-labelledby="quote-modal-title"', page)
        self.assertIn('data-close-quote aria-label="Close quote form"', page)
        self.assertEqual(1, page.count(f'src="{QUOTE_SCRIPT_URL}"'))
        contact = (OUTPUT / "contact" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="quote-form"', contact)

        combined_path = "https://www.sunray-cleaning.com/services/recurring-cleaning/#combined-cleaning-prices"
        self.assertEqual(1, llms.count(combined_path))
        self.assertIn(f"[Request both prices]({combined_path})", llms)
        recurring = (OUTPUT / "services" / "recurring-cleaning" / "index.html").read_text(encoding="utf-8")
        self.assertEqual(1, recurring.count('id="combined-cleaning-prices"'))
        skill_dir = OUTPUT / ".well-known" / "agent-skills"
        skill_index = json.loads((skill_dir / "index.json").read_text(encoding="utf-8"))
        entry = next(item for item in skill_index["skills"] if item["name"] == "request-cleaning-quote")
        skill_bytes = (skill_dir / "request-cleaning-quote" / "SKILL.md").read_bytes()
        self.assertEqual("https://www.sunray-cleaning.com/.well-known/agent-skills/request-cleaning-quote/SKILL.md", entry["url"])
        self.assertEqual(hashlib.sha256(skill_bytes).hexdigest(), entry["sha256"])
        self.assertNotIn(b"\r", skill_bytes)
        skill = skill_bytes.decode("utf-8")
        self.assertEqual(1, skill.count(combined_path))
        self.assertIn(f"[Request both prices]({combined_path})", skill)
        self.assertIn("https://www.sunray-cleaning.com/contact/", skill)
        self.assertIn("Do not invent fixed pricing or availability.", skill)

    def test_agent_resource_catalog_includes_primary_services_and_local_pages(self):
        catalog = json.loads((OUTPUT / ".well-known" / "agent-resources.json").read_text(encoding="utf-8"))
        resource_urls = {resource["url"] for resource in catalog["resources"]}

        for route in (
            "/services/recurring-cleaning/",
            "/services/deep-cleaning/",
            "/service-location/park-city/",
            "/service-location/kimball-junction/",
            "/service-location/heber-city/",
            "/contact/",
        ):
            self.assertIn(f"https://www.sunray-cleaning.com{route}", resource_urls)

    def test_public_quote_prompts_keep_private_location_and_entry_details_for_follow_up(self):
        cities = (
            "canyons-village", "coalville", "daniel", "deer-valley", "heber-city",
            "kamas", "oakley", "old-town-park-city", "snyderville",
        )
        private_details = "Leave street addresses, entry codes and access instructions off the form."
        prompts = {
            **{f"service-location/{city}": private_details for city in cities},
            "service-location/midway": "nearest community in <strong>City or neighborhood</strong>",
            "service-location/summit-county": "your city, neighborhood or nearest community",
            "service-location/wasatch-county": "name the nearest community in <strong>City or neighborhood</strong>",
            "reviews": private_details,
            "services/move-in-move-out-cleaning": "Include the walkthrough deadline if it affects timing.",
            "blog/spring-cleaning-guide-park-city-mountain-homes": private_details,
            "blog/kamas-oakley-recurring-kitchen-cleaning": "Keep entry instructions off the quote form",
            "blog/wasatch-county-move-in-cleaning-summer-relocations": private_details,
        }
        stale_prompts = (
            r"(?i)\b(?:share|provide|include|send|with) (?:us )?(?:the |your )?(?:exact |street )?address\b"
            r"|\b(?:pets, access details|timing, access notes|access window|share property access)\b"
            r"|\b(?:and timing when requesting a quote|share the key handoff)\b"
        )
        faq_expectations = {
            "service-location/deer-valley": "preferred cleaning date, the home's condition and priority rooms",
            "service-location/midway": "City or neighborhood, such as Homestead",
            "service-location/old-town-park-city": "Include general parking or stair details and your preferred timing",
            "service-location/summit-county": "your city, neighborhood or nearest community",
            "service-location/wasatch-county": "Share the city or neighborhood, home size, preferred cleaning date and priority rooms",
            "services/move-in-move-out-cleaning": "Include the walkthrough deadline if it affects timing.",
            "blog/spring-cleaning-guide-park-city-mountain-homes": private_details,
        }
        for route, prompt in prompts.items():
            with self.subTest(route=route):
                page = (OUTPUT / route / "index.html").read_text(encoding="utf-8")
                main = re.search(r"<main[^>]*>.*?</main>", page, re.DOTALL)[0]
                self.assertIn(prompt, main)
                self.assertNotRegex(main, stale_prompts)
                if route in faq_expectations:
                    graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL)[1])["@graph"]
                    faq = next(node for node in graph if node["@type"] == "FAQPage")
                    answers = [item["acceptedAnswer"]["text"] for item in faq["mainEntity"]]
                    self.assertTrue(any(faq_expectations[route] in answer for answer in answers), answers)
                    self.assertNotRegex(" ".join(answers), stale_prompts)

        kimball = (OUTPUT / "service-location/kimball-junction/index.html").read_text(encoding="utf-8")
        self.assertIn("extra attention to shower glass and floors, and elevator access", kimball)

    def test_public_quote_guidance_matches_contact_and_recurring_forms(self):
        base = "https://www.sunray-cleaning.com"
        llms = (OUTPUT / "llms.txt").read_text(encoding="utf-8")
        skills = OUTPUT / ".well-known/agent-skills"
        skill = (skills / "request-cleaning-quote/SKILL.md").read_text(encoding="utf-8")
        opening = llms.split("\n## ", 1)[0]
        self.assertIn("weekly, biweekly (every other week) or monthly house cleaning", opening)
        self.assertIn("Park City, including Silver Summit and Kimball Junction, and in Heber City", opening)
        self.assertIn("The website form starts a quote request. A visit must be scheduled separately.", llms)
        self.assertNotRegex(llms, r"(?im)when to recommend|best pages for AI|review excerpts should be imported|pet[- ]safe")

        required, optional = skill.split("### Required\n", 1)[1].split("### Optional\n", 1)
        optional = optional.split("## Action\n", 1)[0]
        lists = [set(re.findall(r"^- ([^\n]+?)(?: — [^\n]+)?$", section, re.MULTILINE))
                 for section in (required, optional)]
        self.assertEqual([5, 3], [len(fields) for fields in lists])
        for route in ("/contact/", "/services/recurring-cleaning/"):
            body = (OUTPUT / route.strip("/") / "index.html").read_text(encoding="utf-8")
            form = re.search(r'<form\b[^>]*action="/api/quote"[^>]*>.*?</form>', body, re.DOTALL)[0]
            fields = re.findall(r'<label\b[^>]*>([^<]+)<(?:input|select|textarea)\b([^>]*)>', form)
            actual = [set(), set()]
            for label, attrs in fields:
                actual[0 if re.search(r"\brequired\b", attrs) else 1].add(label.strip())
            with self.subTest(route=route):
                self.assertEqual(lists, actual)

        self.assertIn("Do not collect personal details in chat.", skill)
        self.assertIn("Leave exact addresses and access codes out of chat and the quote form.", skill)
        self.assertIn("Do not submit quote requests directly through the API.", skill)
        card = json.loads((OUTPUT / ".well-known/agent-card.json").read_text(encoding="utf-8"))
        description = next(item["description"] for item in card["skills"] if item["id"] == "request-cleaning-quote")
        self.assertIn("The website form is completed by the customer.", description)
        self.assertNotRegex(description, r"(?i)\bcollect\b|\bgather\b")

        for document in (llms, skill):
            urls = set(re.findall(r"\]\((https://[^)]+)\)", document))
            self.assertTrue({base + route for route in (
                "/contact/", "/services/recurring-cleaning/", "/services/deep-cleaning/",
                "/services/recurring-cleaning/#combined-cleaning-prices",
            )}.issubset(urls))
            for url in urls:
                target = urlsplit(url)
                self.assertEqual("www.sunray-cleaning.com", target.netloc)
                page = OUTPUT / target.path.strip("/") / "index.html"
                self.assertTrue(page.is_file(), url)
                if target.fragment:
                    self.assertIn(f'id="{target.fragment}"', page.read_text(encoding="utf-8"))

    def test_generated_pages_do_not_expose_webflow_preview_copy(self):
        offenders = []
        for path in OUTPUT.rglob("*.html"):
            content = path.read_text(encoding="utf-8")
            if "Webflow preview" in content or "planning and Webflow" in content:
                offenders.append(str(path.relative_to(OUTPUT)))

        self.assertEqual([], offenders)

    def test_public_gallery_preserves_original_metadata_and_holds_uncleared_photo_variants(self):
        held_frames = (
            "sun-ray-stovetop-detail-cleaning-action-18",
            "sun-ray-team-kitchen-stovetop-cleaning-19",
            "sun-ray-stovetop-detail-cleaning-closeup-26",
        )
        held_gallery = {f"assets/job-gallery-2026-05/{frame}.jpg" for frame in held_frames}
        held_assets = held_gallery | {
            "assets/photo-about-owner.jpg",
            "assets/sun-ray-team-kitchen-cleaning-action-27.jpg",
            "assets/sunray-elegant/sun-ray-team-kitchen-cleaning-action-27.jpg",
            "assets/sun-ray-stovetop-detail-cleaning-action-30.jpg",
            "assets/sunray-elegant/sun-ray-stovetop-detail-cleaning-action-30.jpg",
            *(f"assets/social-ready-2026-05/{shape}/{frame}-{shape}.jpg"
              for frame in held_frames for shape in ("portrait", "square")),
        }
        for asset in held_assets:
            self.assertTrue((ROOT / asset).is_file(), asset)
            self.assertFalse((OUTPUT / asset).exists(), asset)
        held_names = {Path(asset).name for asset in held_assets}
        for path in OUTPUT.rglob("*"):
            if path.is_file() and path.suffix in {".html", ".json", ".xml", ".txt", ".css", ".js", ".md"}:
                content = path.read_bytes()
                for name in held_names:
                    self.assertNotIn(name.encode(), content, str(path.relative_to(OUTPUT)))

        source_rows = json.loads((ROOT / "data" / "job-gallery.json").read_text(encoding="utf-8"))
        social_rows = json.loads((ROOT / "data" / "social-gallery.json").read_text(encoding="utf-8"))["items"]
        source_rows += [row for row in social_rows if row.get("approved")]
        retired = re.compile(r"airbnb|vrbo|short[- ]term[- ]rental|vacation[- ]rental|turnover|guest[- ]ready", re.I)
        originals = {}
        retired_assets = set()
        for row in source_rows:
            public_copy = " ".join(row.get(field, "") for field in ("name", "service", "alt", "caption"))
            if retired.search(public_copy + " " + " ".join(row.get("keywords", []))):
                retired_assets.add(row["asset"])
            elif row.get("approved") is not False and all(row.get(field) for field in ("asset", "location", "room", "service", "caption", "alt")):
                originals.setdefault(row["asset"], row)
        retired_assets -= originals.keys()
        self.assertTrue(held_gallery <= originals.keys())
        gallery_positions = {asset: index for index, asset in enumerate(originals, start=1) if asset not in held_assets}
        originals = {asset: row for asset, row in originals.items() if asset not in held_assets}
        self.assertTrue(retired_assets)
        self.assertTrue(originals)
        for asset in originals:
            self.assertEqual((ROOT / asset).read_bytes(), (OUTPUT / asset).read_bytes(), asset)

        def slug(value):
            return re.sub(r"[^a-z0-9]+", "-", value.lower().replace("&", " and ")).strip("-") or "all"

        for path in OUTPUT.rglob("*.html"):
            with self.subTest(page=path.relative_to(OUTPUT)):
                page = path.read_text(encoding="utf-8")
                for asset in retired_assets:
                    self.assertNotIn(asset, page)
                figures = re.findall(r'<figure class="job-photo-card" data-gallery-card[^>]*>.*?</figure>', page, re.DOTALL)
                cards = {}
                for figure in figures:
                    image = re.search(r'<img src="/([^"]+)" alt="([^"]*)"', figure)
                    asset, alt = image.groups()
                    self.assertNotIn(asset, cards)
                    row = originals[asset]
                    cards[asset] = row
                    self.assertEqual(row["alt"], html.unescape(alt))
                    self.assertIn(f'<strong>{html.escape(row["caption"])}</strong>', figure)
                    self.assertIn(f'<span>{html.escape(row["room"])} - {html.escape(row["service"])} - {html.escape(row["location"])}</span>', figure)
                    for attribute, field in (("service", "service"), ("room", "room"), ("city", "city"), ("county", "county"), ("location", "location")):
                        self.assertIn(f'data-{attribute}="{slug(row.get(field, ""))}"', figure)

                schema = re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL)
                graph = json.loads(schema.group(1))["@graph"] if schema else []
                photos = [
                    item for item in graph
                    if item.get("@type") == "ImageObject" and "#job-photo-" in item.get("@id", "")
                ]
                self.assertEqual(len(cards), len(photos))
                self.assertEqual(set(cards), {item["contentUrl"].removeprefix("https://www.sunray-cleaning.com/") for item in photos})
                page_schema = next((item for item in graph if item.get("@id", "").endswith("#webpage")), {})
                if photos:
                    self.assertEqual([{"@id": photo["@id"]} for photo in photos], page_schema["image"])
                if path.relative_to(OUTPUT).as_posix() not in EXPECTED_LINK_PREVIEW_ASSETS:
                    if photos:
                        self.assertEqual(photos[0]["contentUrl"], page_schema["primaryImageOfPage"]["url"])
                    else:
                        self.assertNotIn("primaryImageOfPage", page_schema)
                for item in photos:
                    asset = item["contentUrl"].removeprefix("https://www.sunray-cleaning.com/")
                    row = cards[asset]
                    self.assertEqual(row["caption"], item["caption"])
                    self.assertEqual(row["alt"], item["description"])
                    self.assertEqual(row["location"], item["contentLocation"]["name"])
                    self.assertEqual(row.get("city", ""), item["contentLocation"]["address"].get("addressLocality", ""))
                    if row.get("county"):
                        self.assertEqual(f'{row["county"]}, {row["region"]}', item["contentLocation"]["containedInPlace"]["name"])
                    self.assertEqual(row.get("keywords", []), item["keywords"])
                    self.assertIn({"@type": "Service", "name": row["service"]}, item["about"])
                if path == OUTPUT / "gallery" / "index.html":
                    self.assertEqual(list(originals), list(cards))
                    self.assertEqual(
                        [f"https://www.sunray-cleaning.com/gallery/#job-photo-{index}" for index in gallery_positions.values()],
                        [photo["@id"] for photo in photos],
                    )
                    self.assertIn(f'<strong data-gallery-count>{len(cards)}</strong>', page)
                    counts = {
                        "service": Counter(slug(row["service"]) for row in cards.values()),
                        "room": Counter(slug(row["room"]) for row in cards.values()),
                        "location": Counter(slug(row[field]) for row in cards.values() for field in ("city", "county") if row.get(field)),
                    }
                    for category in counts:
                        counts[category]["all"] = len(cards)
                        actual = dict((value, int(count)) for value, count in re.findall(
                            rf'data-gallery-filter="{category}" data-filter-value="([^"]+)"[^>]*>.*?<span>(\d+)</span></button>',
                            page,
                        ))
                        self.assertEqual(counts[category], actual)

    def test_gallery_deduplicates_before_selection_without_inventing_locations(self):
        builder = runpy.run_path(str(ROOT / "tools" / "build-cloudflare-preview.py"))
        original = {
            "asset": "assets/example.jpg", "room": "Kitchen", "service": "Deep cleaning",
            "location": "Summit County, UT", "caption": "Original cleaning caption.",
            "alt": "Original cleaning photo.", "approved": True,
        }
        retired = dict(original, service="Airbnb and VRBO turnover cleaning")
        duplicate = dict(original, location="Midway, UT", caption="Conflicting duplicate.")
        unknown = dict(original, asset="assets/unknown.jpg", location="")
        unapproved = dict(original, asset="assets/unapproved.jpg", approved=False)
        self.assertEqual([original], builder["public_gallery_items"]([retired, original, duplicate, unknown, unapproved]))

    def test_gallery_feature_uses_verified_park_city_photo_and_quote_paths(self):
        page = (OUTPUT / "gallery" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<link rel="canonical" href="https://www.sunray-cleaning.com/gallery/">', page)
        self.assertIn("<title>House Cleaning Photos in Park City and Heber City | Sun Ray</title>", page)
        self.assertIn('href="../contact/#quote-form" data-open-quote data-quote-recurring>Recurring cleaning quote</a>', page)
        self.assertIn('href="../contact/#quote-form" data-open-quote>Get a quote</a>', page)
        self.assertIn('href="#local-gallery-title">View the gallery</a>', page)
        self.assertIn('<meta name="robots" content="index, follow">', page)
        self.assertIn("Shower detail cleaning to remove buildup and restore the space.", page)
        self.assertIn("<strong>Park City, UT · Deep cleaning.</strong>", page)
        self.assertIn('src="/assets/job-gallery-2026-05/sun-ray-shower-cleaning-action-21.jpg" alt="Bathroom deep cleaning photo for Park City homes by Sun Ray Cleaning Services"', page)
        self.assertIn("Elegant living room reset for a homeowner or second-home owner. <strong>Summit County, UT.</strong>", page)
        for relative in ("services/recurring-cleaning", "service-location/park-city", "service-location/kimball-junction"):
            self.assertIn(f'href="../{relative}/#combined-cleaning-prices"', page)
            target = (OUTPUT / relative / "index.html").read_text(encoding="utf-8")
            self.assertIn('id="combined-cleaning-prices"', target)
            self.assertIn('data-quote-both-prices>Request both prices</a>', target)
        for phrase in ("local SEO", "descriptive local filenames", "high-intent cleaning", "future uploads", "guest-ready"):
            self.assertNotIn(phrase, page)
        self.assertIn('href="../contact/#quote-form" data-open-quote>Get a quote</a>', page)

    def test_buyer_intent_pages_keep_answers_and_proof_without_generic_sections(self):
        pages = {
            "index.html": "Park City &amp; Heber Valley <span class=\"accent\">home cleaning.</span>",
            "services/deep-cleaning/index.html": "Deep cleaning for Park City, Heber and Midway homes.",
            "services/recurring-cleaning/index.html": "Recurring cleaning for Park City, Heber City and Midway homes.",
        }
        for relative_path, heading in pages.items():
            with self.subTest(page=relative_path):
                content = (OUTPUT / relative_path).read_text(encoding="utf-8")
                self.assertIn(heading, content)
                self.assertIn("data-open-quote", content)
                self.assertIn("review-proof", content)
                self.assertIn("local-photo-gallery", content)
                self.assertEqual(3, content.count('class="job-photo-card"'))
                self.assertNotIn("seo-answer-network", content)
                self.assertNotIn("data-map-section", content)

        home = (OUTPUT / "index.html").read_text(encoding="utf-8")
        recurring = (OUTPUT / "services/recurring-cleaning/index.html").read_text(encoding="utf-8")
        other_service = (OUTPUT / "services/move-in-move-out-cleaning/index.html").read_text(encoding="utf-8")
        self.assertNotIn("highest-demand services match the local market", home)
        self.assertNotIn("search intent that matter locally", home)
        self.assertIn("What affects recurring-cleaning pricing?", recurring)
        self.assertIn('services/deep-cleaning/">compare one-time deep cleaning</a>', recurring)
        self.assertIn("seo-answer-network", other_service)

    def test_hidden_trustindex_fallback_cannot_override_its_hidden_state(self):
        styles = (OUTPUT / "styles.css").read_text(encoding="utf-8")

        self.assertIn(".trustindex-badge-fallback[hidden] {\n  display: none !important;\n}", styles)

    def test_worker_static_assets_use_a_real_404(self):
        assets = tomllib.loads((ROOT / "wrangler.worker.toml").read_text(encoding="utf-8"))["assets"]
        self.assertEqual("404-page", assets["not_found_handling"])
        self.assertTrue({"/404", "/404/"} <= set(assets["run_worker_first"]))

    def test_markdown_negotiation_is_homepage_only(self):
        function_source = (ROOT / "functions" / "index.js").read_text(encoding="utf-8")
        self.assertIn('url.pathname === "/"', function_source)

    def test_explicit_404_routes_return_the_error_document(self):
        pages_function = (ROOT / "functions" / "404.js").read_text(encoding="utf-8")
        worker_source = (ROOT / "worker.js").read_text(encoding="utf-8")

        self.assertIn('new URL("/__sunray_custom_404__", request.url)', pages_function)
        self.assertIn("status: 404", pages_function)
        self.assertIn('url.pathname === "/404"', worker_source)
        self.assertIn("serveNotFoundPage(request, env)", worker_source)


if __name__ == "__main__":
    unittest.main()
