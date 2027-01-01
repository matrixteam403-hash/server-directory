import json
import re
from collections import Counter
from datetime import date
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

R = Path(__file__).resolve().parent.parent
PERSIAN_RE = re.compile(r"[\u0600-\u06FF]")
MARKDOWN_RE = re.compile(r"\*\*|`|~~")


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.hrefs = []
        self.refs = []
        self.i18n_keys = set()
        self.lang_buttons = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.ids.add(attrs["id"])
        if attrs.get("href"):
            self.hrefs.append((tag, attrs["href"]))
        if tag in ("link", "img", "script", "source") and attrs.get("href"):
            self.refs.append(attrs["href"])
        if tag in ("img", "script", "source") and attrs.get("src"):
            self.refs.append(attrs["src"])
        for attr in ("data-i18n", "data-i18n-placeholder", "data-i18n-aria"):
            if attrs.get(attr):
                self.i18n_keys.add(attrs[attr])
        if attrs.get("data-lang"):
            self.lang_buttons.append(attrs["data-lang"])


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((R / "data.json").read_text(encoding="utf-8"))
        cls.index = (R / "index.html").read_text(encoding="utf-8")
        cls.template = (R / "template.html").read_text(encoding="utf-8")
        cls.english = json.loads((R / "translations" / "en.json").read_text(encoding="utf-8"))

    def test_structure(self):
        data = self.data
        self.assertEqual(len(data), 198)
        self.assertEqual(sorted(x["id"] for x in data), list(range(1, 199)))
        self.assertEqual({x["group"] for x in data}, set(range(1, 11)))
        self.assertTrue({x["status"] for x in data} <= {"active", "conditional", "inactive"})
        for x in data:
            for key in ("name", "url", "description", "limits", "solutions"):
                self.assertTrue(x.get(key), f"Missing {key} in entry {x['id']}")
                self.assertIsInstance(x[key], str)
            parsed = urlparse(x["url"])
            self.assertIn(parsed.scheme, ("http", "https"), f"Bad URL for entry {x['id']}")
            self.assertTrue(parsed.netloc, f"Missing host for entry {x['id']}")
            self.assertNotIn(" ", x["url"], f"Whitespace in URL for entry {x['id']}")
            for key in ("name", "description", "limits", "solutions"):
                self.assertIsNone(MARKDOWN_RE.search(x[key]), f"Markdown left in {key} for entry {x['id']}")

    def test_no_duplicate_names_or_urls(self):
        names = [x["name"].strip().lower() for x in self.data]
        en_names = [x["en"]["name"].strip().lower() for x in self.data]
        self.assertEqual(len(names), len(set(names)), "Duplicate service names")
        self.assertEqual(len(en_names), len(set(en_names)), "Duplicate English service names")

        def normalised(url):
            parsed = urlparse(url.strip().lower())
            host = parsed.netloc.removeprefix("www.")
            path = parsed.path.rstrip("/")
            return host + path + (f"?{parsed.query}" if parsed.query else "")

        # Only the exact github.com root may repeat (the GitHub Actions / Windows
        # RDP workflow entries both point there); every other URL, including
        # other github.com paths, must be unique after normalisation.
        duplicates = {u for u, n in Counter(normalised(x["url"]) for x in self.data).items() if n > 1}
        self.assertLessEqual(duplicates, {"github.com"}, f"Duplicate service URLs: {sorted(duplicates)}")

    def test_urls_have_no_tracking_params_or_whitespace(self):
        tracking = re.compile(r"(^|[?&])(utm_[a-z]+|fbclid|gclid)=", re.I)
        for item in self.data:
            url = item["url"]
            self.assertEqual(url, url.strip(), item["name"])
            self.assertNotRegex(url, r"\s", item["name"])
            self.assertIsNone(tracking.search(url), f"tracking parameter in {url}")

    def test_all_service_links_use_https(self):
        insecure = [f"{x['id']} {x['url']}" for x in self.data if not x["url"].startswith("https://")]
        self.assertEqual(insecure, [], "Service links must use https://")

    def test_text_fields_are_trimmed_and_english_is_filled(self):
        for x in self.data:
            for key in ("name", "url", "description"):
                self.assertTrue(x[key] and x[key] == x[key].strip(), f"{key} of entry {x['id']} is empty or has stray spaces")
            self.assertTrue(x["en"]["name"] and x["en"]["description"], f"English text missing for entry {x['id']}")

    def test_ids_are_unique_and_consecutive(self):
        ids = [x["id"] for x in self.data]
        self.assertEqual(sorted(ids), list(range(1, len(ids) + 1)))

    def test_card_offer_pick_fields(self):
        for x in self.data:
            self.assertIn(x["card"], ("yes", "no", "unknown"), x["id"])
            self.assertIn(x["offer"], ("free", "credit"), x["id"])
            self.assertIsInstance(x["pick"], bool)
            for key in ("description", "limits", "solutions"):
                self.assertNotIn("برچسب‌ها", x[key], f"Tag line leaked into {key} of entry {x['id']}")
        picks = [x for x in self.data if x["pick"]]
        self.assertGreaterEqual(len(picks), 6)
        self.assertTrue(all(x["status"] != "inactive" for x in picks))
        self.assertEqual({x["offer"] for x in self.data}, {"free", "credit"})
        self.assertTrue({"yes", "no"} <= {x["card"] for x in self.data})

    def test_mega_batch_2026_12_30(self):
        batch = [x for x in self.data if x.get("addedAt") == "2026-12-30"]
        self.assertGreaterEqual(len(batch), 50)
        for x in batch:
            self.assertTrue(x["url"].startswith("https://"), x["url"])
        names = {x["en"]["name"] for x in self.data}
        for expected in ("Cloudflare Tunnel", "Aternos (free Minecraft servers)", "Kaggle Notebooks (free GPU and TPU)",
                         "Tailscale (Personal plan)", "Qdrant Cloud (Free Tier)", "Cloudinary (Free plan)"):
            self.assertIn(expected, names)

    def test_merged_branches_kept(self):
        names = {x["en"]["name"] for x in self.data}
        # main (#7) and auto-maintenance (#6) additions must survive the sync
        for expected in ("E2B Sandbox", "Blaxel Sandbox", "Silly Development", "FadeHost (App Hosting)", "HOKAS",
                         "Daki Hosting", "PC Place", "Weeny Cloud", "NeoHeberg Free VPS", "Hoody Free"):
            self.assertIn(expected, names)
        nodaroo = [x for x in self.data if "nodaroo" in x["url"]]
        self.assertEqual(len(nodaroo), 1)
        self.assertEqual(nodaroo[0]["status"], "inactive")

    def test_layout_v3_markup(self):
        for needle in ('class="stats-bar"', 'id="picks"', 'class="cat-nav"', 'id="offers"', 'id="card-chip"',
                       "function renderSections(", "position:sticky;top:var(--head-h)", 'data-stat="nocard"',
                       "params.set('offer',offer)", "params.set('card',card)"):
            self.assertIn(needle, self.index)

    def test_english_complete(self):
        self.assertEqual(set(self.english), {str(i) for i in range(1, 199)})
        for x in self.data:
            source = self.english[str(x["id"])]
            self.assertEqual(set(x["en"]), {"name", "description", "limits", "solutions"})
            self.assertEqual(x["en"], {k: source[k].strip() for k in ("name", "description", "limits", "solutions")})
            for key in ("name", "description", "limits", "solutions"):
                value = x["en"][key]
                self.assertTrue(value, f"Missing English {key} in entry {x['id']}")
                self.assertIsNone(PERSIAN_RE.search(value), f"Persian text in English {key} for entry {x['id']}")
                self.assertIsNone(MARKDOWN_RE.search(value), f"Markdown left in English {key} for entry {x['id']}")

    def test_new_badge_expires_after_three_days(self):
        self.assertIn("function isNewEntry(x)", self.template)
        self.assertIn("Date.now()-added<3*864e5", self.template)
        self.assertIn("new-badge", self.template)
        added = [x for x in self.data if x.get("addedAt")]
        self.assertTrue(added)
        for x in added:
            self.assertRegex(x["addedAt"], r"^\d{4}-\d{2}-\d{2}$")
            # must be a real calendar date, not e.g. 2026-99-99
            date.fromisoformat(x["addedAt"])
        # the "recently added" stat must expire with the badge, not count the
        # newest batch forever
        self.assertIn("new:DATA.filter(isNewEntry).length", self.template)
        # search-hint hide rule must use the general sibling combinator (the
        # clear button sits between the input and the hint)
        self.assertIn(".search:not(:placeholder-shown)~.search-hint", self.template)
        self.assertNotIn(".search:not(:placeholder-shown)+.search-hint", self.template)
        self.assertNotIn(".search:has(.search-clear", self.template)
        # highlight matches raw text and escapes segments, never entities
        self.assertIn("esc(text.slice(last,m.index))", self.template)

    def test_embedded(self):
        s = (R / "index.html").read_text(encoding="utf-8")
        embedded = json.loads(re.search(r"const DATA=(.*?);\nconst GROUPS=", s, re.S).group(1))
        self.assertEqual(embedded, self.data)
        self.assertNotIn("__DATA__", self.index)

    def test_seo_markup_is_in_template_and_generated_page(self):
        twitter_site = '<meta name="twitter:site" content="@MatrixTeam403">'
        self.assertIn(twitter_site, self.template)
        self.assertIn(twitter_site, self.index)

        json_ld_pattern = r'<script type="application/ld\+json">(.*?)</script>'
        template_data = [json.loads(block) for block in re.findall(json_ld_pattern, self.template, re.S)]
        index_data = [json.loads(block) for block in re.findall(json_ld_pattern, self.index, re.S)]
        self.assertTrue(template_data, "JSON-LD must exist in template.html")
        self.assertEqual(template_data, index_data)
        self.assertTrue(all(item["@context"] == "https://schema.org" for item in template_data))
        self.assertTrue(
            any(
                child.get("@type") == "Organization"
                for item in template_data
                for child in item.get("@graph", [])
            ),
            "Organization structured data must remain present",
        )

    def test_sort_options(self):
        self.assertIn("const SORTS=['default','name','status','group','newest','nocard'];", self.index)
        self.assertIn("params.set('sort',sortBy)", self.index)
        self.assertIn("if(so&&SORTS.includes(so))sortBy=so;", self.index)
        values = re.findall(r'<option value="([^"]+)" data-i18n="sort', self.index)
        self.assertEqual(values, ["default", "name", "status", "group", "newest", "nocard"])
        self.assertIn("const CARD_RANK={no:0,unknown:1,yes:2};", self.index)
        self.assertIn("active:0,conditional:1,inactive:2", self.index.replace(" ", ""))

    def test_page_shell_and_assets(self):
        self.assertTrue(self.index.lstrip().lower().startswith("<!doctype html>"))
        self.assertRegex(self.index, r'<html lang="fa" dir="rtl">')
        self.assertIn('<link rel="canonical" href="https://matrixteam.cv/server-directory/">', self.index)
        self.assertIn("MATRIX TEAM · SERVER DIRECTORY", self.index)
        self.assertIn('class="warning"', self.index)
        self.assertIn("assets/fonts/Vazirmatn-latin-arabic.woff2", self.index)
        self.assertTrue((R / "assets" / "fonts" / "Vazirmatn-latin-arabic.woff2").stat().st_size > 20000)
        self.assertTrue((R / "assets" / "fonts" / "OFL.txt").exists())
        for banned in ("fonts.googleapis", "fonts.gstatic", "cdnjs", "unpkg", "cdn.jsdelivr"):
            self.assertNotIn(banned, self.index.lower())
        self.assertNotIn("@import", self.index)

    def test_links_and_i18n_keys(self):
        parser = PageParser()
        parser.feed(self.index)
        self.assertEqual(sorted(set(parser.lang_buttons)), ["en", "fa"])
        self.assertEqual(len(parser.lang_buttons), 4)  # header + compare dialog
        for tag, href in parser.hrefs:
            if href.startswith("#"):
                self.assertIn(href[1:], parser.ids, f"Broken anchor {href}")
            elif href.startswith(("http://", "https://")):
                parsed = urlparse(href)
                self.assertEqual(parsed.scheme, "https", f"Insecure link {href}")
                self.assertTrue(parsed.netloc, f"Bad link {href}")
            else:
                target = href.split("#")[0].split("?")[0]
                self.assertTrue(target and (R / target).exists(), f"Missing local target {href}")
        for ref in parser.refs:
            if not ref.startswith(("http://", "https://", "data:")):
                target = ref.split("#")[0].split("?")[0]
                self.assertTrue((R / target).exists(), f"Missing local asset {ref}")
        for x in self.data:
            parsed = urlparse(x["url"])
            self.assertTrue(parsed.netloc and parsed.scheme in ("http", "https"))

        block = re.search(r"const I18N=\{(.*?)\n\};\nconst STATUS_LABELS=", self.template, re.S)
        self.assertIsNotNone(block, "I18N block not found")
        fa_part, en_part = block.group(1).split("  en:{", 1)
        fa_keys = set(re.findall(r"^    (\w+):", fa_part, re.M))
        en_keys = set(re.findall(r"^    (\w+):", en_part, re.M))
        self.assertEqual(fa_keys, en_keys, "FA and EN dictionaries must have the same keys")
        missing = parser.i18n_keys - fa_keys
        self.assertFalse(missing, f"Missing I18N keys: {sorted(missing)}")

    def test_heavy_batch_2026_12_31(self):
        by_name = {x["en"]["name"]: x for x in self.data}
        added = ("AwardSpace (Free hosting)", "Byet Host (Free hosting)", "dynv6 (Free dynamic DNS)",
                 "SingleStore Helios (Free Shared cluster)", "Nile (Free Postgres plan)", "Codemagic (free build minutes)",
                 "Buildkite (Free plan)", "Azure Pipelines (free CI/CD job)", "AppVeyor (Open-source free plan)",
                 "mybinder.org (free Jupyter sessions)", "Koofr (10 GB free)", "LuaDNS (Free plan)",
                 "Tunnelmole (Free tunnels)", "LocalXpose (Starter plan)", "Azure App Service (Free F1 plan)")
        for name in added:
            self.assertIn(name, by_name)
            x = by_name[name]
            self.assertEqual(x.get("addedAt"), "2026-12-31", name)
            self.assertTrue(x["url"].startswith("https://"), name)
            self.assertIn("Source: https://", x["en"]["description"], name)
        # removed: expired campaign, duplicate moved to Sevalla, registrar whose free offer ended
        urls = {x["url"] for x in self.data}
        for gone in ("https://botkeep.cloud/halloween-free", "https://kinsta.com/static-site-hosting/", "https://indo.domains/"):
            self.assertNotIn(gone, urls)
        # card facts verified on official pages
        self.assertEqual(by_name["Cloudflare R2"]["card"], "yes")
        self.assertEqual(by_name["Google Cloud Free Tier (Compute Engine e2-micro)"]["card"], "yes")
        fly = by_name["Fly.io (Free plan)"]
        self.assertEqual((fly["card"], fly["offer"]), ("yes", "free"))
        self.assertEqual(by_name["Upload.am (25 GB free)"]["status"], "active")

    def test_hide_inactive_and_expand_all_ui(self):
        for needle in ('id="live-chip"', 'data-i18n="hideInactiveChip"', "params.set('live','1')",
                       "if(params.get('live')==='1')live=true;", "(!l||x.status!=='inactive')",
                       'id="expand-all"', "function syncExpandAll()", 'data-clear="live"'):
            self.assertIn(needle, self.index)
        # every filter reset also clears the hide-inactive toggle
        self.assertEqual(self.template.count("live=false;searchEl.value=''"), 3)


class HtmlSafetyTests(unittest.TestCase):
    def test_images_have_alt_and_blank_links_are_noopener(self):
        import re
        from pathlib import Path
        html = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
        for tag in re.findall(r"<img\b[^>]*>", html):
            self.assertIn("alt=", tag, tag[:80])
        for tag in re.findall(r'<a\b[^>]*target="_blank"[^>]*>', html):
            self.assertIn("noopener", tag, tag[:80])


if __name__ == "__main__":
    unittest.main()
