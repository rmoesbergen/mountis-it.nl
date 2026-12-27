import html.parser
import pathlib
import re
import shutil
import subprocess
import unittest
import urllib.parse
import xml.etree.ElementTree as ET


ROOT = pathlib.Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
SITE_HOSTS = {"mountis-it.nl", "www.mountis-it.nl"}
CSS_URL = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)", re.IGNORECASE)


class ReferenceParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.references = []
        self.ids = set()
        self.icons = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if "id" in attributes:
            self.ids.add(attributes["id"])
        if tag == "a" and "name" in attributes:
            self.ids.add(attributes["name"])
        if tag == "link" and "icon" in attributes.get("rel", "").lower().split():
            self.icons.append(attributes.get("href"))

        for attribute in ("href", "src", "poster", "data", "action"):
            value = attributes.get(attribute)
            if value:
                self.references.append(value)


class StaticSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = SITE
        cls.html_files = sorted(cls.root.rglob("*.html"))
        cls.html_parsers = {}
        for path in cls.html_files:
            parser = ReferenceParser()
            parser.feed(path.read_text(encoding="utf-8"))
            cls.html_parsers[path] = parser

    def test_local_references_and_fragments_resolve(self):
        self.assertTrue(self.html_files, "No HTML pages found")
        errors = []
        reference_sources = [
            (path, parser.references, "HTML")
            for path, parser in self.html_parsers.items()
        ]
        for css_path in self.root.rglob("*.css"):
            css_text = css_path.read_text(encoding="utf-8")
            reference_sources.append((
                css_path,
                [match.group(2) for match in CSS_URL.finditer(css_text)],
                "CSS",
            ))
        sitemap_path = self.root / "sitemap.xml"
        try:
            sitemap_references = [
                element.text
                for element in ET.parse(sitemap_path).iter()
                if element.tag.endswith("}loc") and element.text
            ]
            if not sitemap_references:
                errors.append("sitemap.xml: no URL entries found")
            reference_sources.append((sitemap_path, sitemap_references, "sitemap"))
        except (ET.ParseError, OSError) as error:
            errors.append(f"sitemap.xml: unable to read sitemap ({error})")

        for source, references, reference_type in reference_sources:
            for value in references:
                parsed = urllib.parse.urlsplit(value)
                if parsed.netloc and parsed.hostname not in SITE_HOSTS:
                    continue
                if parsed.scheme and parsed.scheme not in {"http", "https"}:
                    continue

                decoded_path = urllib.parse.unquote(parsed.path)
                if decoded_path:
                    target = (
                        self.root / decoded_path.lstrip("/")
                        if decoded_path.startswith("/")
                        else source.parent / decoded_path
                    )
                    try:
                        target = target.resolve()
                        target.relative_to(self.root)
                    except ValueError:
                        errors.append(f"{source.relative_to(self.root)}: {value!r} escapes the site root")
                        continue
                    if target.is_dir():
                        target /= "index.html"
                else:
                    target = source

                if not target.is_file():
                    errors.append(
                        f"{source.relative_to(self.root)}: missing {reference_type} reference {value!r}"
                    )
                    continue

                fragment = urllib.parse.unquote(parsed.fragment)
                if not fragment or target.suffix.lower() not in {".html", ".svg"}:
                    continue

                if target.suffix.lower() == ".html":
                    target_parser = self.html_parsers.get(target)
                    if target_parser is None:
                        target_parser = ReferenceParser()
                        target_parser.feed(target.read_text(encoding="utf-8"))
                        self.html_parsers[target] = target_parser
                    ids = target_parser.ids
                else:
                    try:
                        ids = {
                            element.attrib["id"]
                            for element in ET.parse(target).iter()
                            if "id" in element.attrib
                        }
                    except ET.ParseError as error:
                        errors.append(f"{target.relative_to(self.root)}: invalid SVG XML ({error})")
                        continue

                if fragment not in ids:
                    errors.append(
                        f"{source.relative_to(self.root)}: {value!r} points to missing fragment #{fragment}"
                    )

        self.assertFalse(errors, "Broken local references found:\n" + "\n".join(errors))

    def test_sitemap_covers_all_pages(self):
        sitemap_path = self.root / "sitemap.xml"
        sitemap_urls = [
            element.text
            for element in ET.parse(sitemap_path).iter()
            if element.tag.endswith("}loc") and element.text
        ]
        sitemap_paths = {
            urllib.parse.urlsplit(url).path
            for url in sitemap_urls
            if urllib.parse.urlsplit(url).hostname in SITE_HOSTS
        }

        page_paths = set()
        for path in self.html_files:
            if path.name == "404.html":
                continue
            relative_path = path.relative_to(self.root)
            if relative_path.name == "index.html":
                route = relative_path.parent.as_posix()
                page_paths.add("/" if route == "." else f"/{route}/")
            else:
                page_paths.add(f"/{relative_path.as_posix()}")

        missing_pages = sorted(page_paths - sitemap_paths)
        self.assertFalse(missing_pages, "Pages missing from sitemap.xml:\n" + "\n".join(missing_pages))

    def test_favicon_is_declared_on_every_page(self):
        for path, parser in self.html_parsers.items():
            self.assertEqual(
                parser.icons,
                ["/logo-300x300.svg", "/favicon.ico"],
                f"{path.relative_to(self.root)} favicon declarations",
            )

        favicon = self.root / "favicon.ico"
        self.assertTrue(favicon.is_file(), "favicon.ico is missing")
        self.assertEqual(favicon.read_bytes()[:4], b"\x00\x00\x01\x00", "favicon.ico is invalid")

        original_logo = self.root / "logo-300x300.svg"
        self.assertTrue(original_logo.is_file(), "Original SVG favicon is missing")
        ET.parse(original_logo)

    def test_nginx_uses_custom_404_and_hides_version_tokens(self):
        config_path = ROOT / "deploy" / "default.conf"
        self.assertTrue(config_path.is_file(), "Nginx server config is missing")
        config = config_path.read_text(encoding="utf-8")
        dockerfile = (ROOT / "deploy" / "Dockerfile").read_text(encoding="utf-8")
        nginx_config_path = ROOT / "deploy" / "nginx.conf"
        self.assertTrue(nginx_config_path.is_file(), "Nginx main config is missing")
        nginx_config = nginx_config_path.read_text(encoding="utf-8")

        self.assertIn("server_tokens off;", config)
        self.assertIn("error_page 404 /404.html;", config)
        self.assertIn("listen 8080;", config)
        self.assertIn("COPY deploy/default.conf /etc/nginx/conf.d/default.conf", dockerfile)
        self.assertIn("FROM nginx:alpine", dockerfile)
        self.assertIn("COPY deploy/nginx.conf /etc/nginx/nginx.conf", dockerfile)
        self.assertIn("USER nginx", dockerfile)
        self.assertIn("chown -R nginx:nginx /var/cache/nginx", dockerfile)
        self.assertIn("user nginx;", nginx_config)
        self.assertIn("pid /tmp/nginx.pid;", nginx_config)

    def test_javascript_syntax(self):
        javascript_files = sorted(self.root.rglob("*.js"))
        self.assertTrue(javascript_files, "No JavaScript files found")
        node = shutil.which("node")
        self.assertIsNotNone(node, "Node.js is required to validate JavaScript syntax")

        errors = []
        for path in javascript_files:
            result = subprocess.run(
                [node, "--check", str(path)],
                cwd=self.root,
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode:
                errors.append(f"{path.relative_to(self.root)}:\n{result.stderr.strip()}")

        self.assertFalse(errors, "JavaScript syntax errors found:\n" + "\n".join(errors))


if __name__ == "__main__":
    unittest.main()
