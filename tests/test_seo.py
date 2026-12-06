#!/usr/bin/env python3
"""Validate search engine metadata, structured data, robots.txt, sitemap.xml, and privacy guards."""

import glob
import json
import os
import re
import xml.etree.ElementTree as ET

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE_URL = "https://paulsnider.net"

CORE_PAGES = {
    "index.html": f"{SITE_URL}/",
    "projects.html": f"{SITE_URL}/projects.html",
    "blog.html": f"{SITE_URL}/blog.html",
    "library.html": f"{SITE_URL}/library.html",
}

PRIVATE_PAGES = [
    "private.html",
    "family/events.html",
    "family/kitchen.html",
    "family/events-old.html",
]

DISALLOWED_URL_FRAGMENTS = ["/family/", "/JrCurrent/", "/WillsGames/", "/PacMan/", "/private.html"]


def extract_head(rel_path: str) -> str:
    content = open(os.path.join(REPO_ROOT, rel_path), encoding="utf-8").read()
    idx = content.lower().find("</head>")
    assert idx != -1, f"Missing </head> in {rel_path}"
    return content[:idx]


def assert_public_page_seo(rel_path: str, expected_canonical: str, is_blog_post: bool):
    head = extract_head(rel_path)

    # Exactly one canonical link matching expected URL
    canonicals = re.findall(r'<link\s+rel=["\']canonical["\']\s+href=["\']([^"\']+)["\']', head, flags=re.I)
    assert canonicals == [expected_canonical], f"{rel_path}: canonicals={canonicals}, expected [{expected_canonical}]"

    # Exactly one non-empty meta description
    descs = re.findall(r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']', head, flags=re.I)
    assert len(descs) == 1, f"{rel_path}: expected 1 description, found {len(descs)}"
    assert 30 <= len(descs[0].strip()) <= 200, f"{rel_path}: unexpected description length {len(descs[0])}: {descs[0]}"

    # Robots index, follow (never noindex on public pages)
    assert re.search(r'<meta\s+name=["\']robots["\']\s+content=["\']index,\s*follow["\']', head, flags=re.I), (
        f"{rel_path}: missing index, follow robots tag"
    )
    assert "noindex" not in head.lower(), f"{rel_path}: unexpected noindex on public page"

    # Required Open Graph and Twitter tags
    for prop in ["og:type", "og:site_name", "og:title", "og:description", "og:url", "og:image"]:
        matches = re.findall(rf'<meta\s+property=["\']{re.escape(prop)}["\']\s+content=["\']([^"\']+)["\']', head, flags=re.I)
        assert len(matches) == 1, f"{rel_path}: expected 1 {prop}, found {len(matches)}"
        assert matches[0].strip(), f"{rel_path}: empty {prop}"
        if prop == "og:url":
            assert matches[0] == expected_canonical, f"{rel_path}: og:url mismatch {matches[0]}"
        if prop == "og:image":
            assert matches[0].startswith("https://"), f"{rel_path}: og:image must be absolute https URL: {matches[0]}"
            assert "paulsnider.com" not in matches[0], f"{rel_path}: typo domain paulsnider.com in og:image: {matches[0]}"
            if matches[0].startswith(f"{SITE_URL}/"):
                local_img = os.path.join(REPO_ROOT, matches[0].replace(f"{SITE_URL}/", "", 1))
                assert os.path.isfile(local_img), f"{rel_path}: missing local og:image asset {local_img}"

    for name in ["twitter:card", "twitter:site", "twitter:creator", "twitter:title", "twitter:description", "twitter:image"]:
        matches = re.findall(rf'<meta\s+name=["\']{re.escape(name)}["\']\s+content=["\']([^"\']+)["\']', head, flags=re.I)
        assert len(matches) == 1, f"{rel_path}: expected 1 {name}, found {len(matches)}"
        assert matches[0].strip(), f"{rel_path}: empty {name}"

    if is_blog_post:
        pub = re.findall(r'<meta\s+property=["\']article:published_time["\']\s+content=["\'](\d{4}-\d{2}-\d{2})["\']', head, flags=re.I)
        assert len(pub) == 1, f"{rel_path}: missing ISO article:published_time"

    # Valid JSON-LD
    ld_blocks = re.findall(r'<script\s+type=["\']application/ld\+json["\'][^>]*>([\s\S]*?)</script>', head, flags=re.I)
    assert len(ld_blocks) == 1, f"{rel_path}: expected 1 JSON-LD block, found {len(ld_blocks)}"
    ld = json.loads(ld_blocks[0])
    assert ld.get("@context") == "https://schema.org", f"{rel_path}: invalid JSON-LD @context"
    if is_blog_post:
        assert ld.get("@type") == "BlogPosting", f"{rel_path}: expected BlogPosting JSON-LD"
        assert ld.get("url") == expected_canonical, f"{rel_path}: JSON-LD url mismatch"
        assert re.match(r"^\d{4}-\d{2}-\d{2}$", ld.get("datePublished", "")), f"{rel_path}: invalid datePublished"


def main():
    blog_files = sorted(glob.glob("blogs/blog-post-*.html", root_dir=REPO_ROOT))
    assert len(blog_files) >= 40, f"Expected at least 40 blog posts, found {len(blog_files)}"

    expected_urls = set()
    for rel, canonical in CORE_PAGES.items():
        assert_public_page_seo(rel, canonical, is_blog_post=False)
        expected_urls.add(canonical)

    for rel in blog_files:
        canonical = f"{SITE_URL}/{rel}"
        assert_public_page_seo(rel, canonical, is_blog_post=True)
        expected_urls.add(canonical)

    # Verify private pages stay noindex
    for rel in PRIVATE_PAGES:
        head = extract_head(rel)
        assert "noindex" in head.lower(), f"{rel}: private page must retain noindex"

    # Verify robots.txt
    robots = open(os.path.join(REPO_ROOT, "robots.txt"), encoding="utf-8").read()
    assert f"Sitemap: {SITE_URL}/sitemap.xml" in robots, "robots.txt missing Sitemap directive"
    assert "Allow: /family/*.ics$" in robots, "robots.txt must keep ICS feed allow rule"
    for frag in DISALLOWED_URL_FRAGMENTS:
        assert f"Disallow: {frag}" in robots, f"robots.txt missing Disallow: {frag}"

    # Verify sitemap.xml
    tree = ET.parse(os.path.join(REPO_ROOT, "sitemap.xml"))
    root = tree.getroot()
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [el.text for el in root.findall("sm:url/sm:loc", ns)]
    assert len(locs) == len(set(locs)), "Duplicate URLs in sitemap.xml"
    assert set(locs) == expected_urls, (
        f"sitemap.xml mismatch: missing={expected_urls - set(locs)}, extra={set(locs) - expected_urls}"
    )
    for loc in locs:
        for frag in DISALLOWED_URL_FRAGMENTS:
            assert frag not in loc, f"Private URL leaked into sitemap.xml: {loc}"

    # Verify llms.txt has no private URLs
    llms = open(os.path.join(REPO_ROOT, "llms.txt"), encoding="utf-8").read()
    assert f"{SITE_URL}/projects.html" in llms
    assert "https://allplays.ai" in llms and "https://allcamps.ai" in llms
    for frag in DISALLOWED_URL_FRAGMENTS:
        assert frag not in llms, f"Private URL leaked into llms.txt: {frag}"

    print(f"test_seo.py: all assertions passed ({len(expected_urls)} public pages verified)")


if __name__ == "__main__":
    main()
