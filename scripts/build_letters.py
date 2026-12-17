#!/usr/bin/env python3
"""Build the letters from posts/*.md.

Each post is posts/YYYY-MM-DD-slug.md, starting with a header:

    ---
    title: My title
    date: 2026-10-21
    summary: One-line summary shown on the letters list.
    ---

followed by the article. Supported: blank line = new paragraph, "## " and "### "
headings, "> " quote, **bold**, *italic*, [text](url), and images on their own
line: ![description](/images/letters/photo.jpg "optional caption"). Wrap an image in
[...](url) to make it clickable. Lines starting "1. ", "2. " make a numbered list.
Output: letters/index.html, letters/<slug>/index.html, sitemap.xml and feed.xml. No dependencies.
"""
import datetime, email.utils, html, json, pathlib, re, shutil, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
POSTS, LETTERS, TPL = ROOT / "posts", ROOT / "letters", ROOT / "scripts"
SITE = "https://herveky.com"
# Public pages besides the letters. Private pages are deliberately not listed.
STATIC_PAGES = ["/"]


def inline(text):
    text = html.escape(text, quote=False)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+|/[^)\s]*)\)", r'<a href="\2">\1</a>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", text)
    return text


def render(body):
    out = []
    for block in re.split(r"\n\s*\n", body.strip()):
        block = block.strip()
        if not block:
            continue
        linked = re.fullmatch(r'\[(!\[.*\))\]\(((?:https?://|/)\S+?)\)', block)
        if linked:
            block = linked.group(1)
        img = re.fullmatch(r'!\[(.*?)\]\(((?:https?://|/)\S+?)(?:\s+"(.*?)")?\)', block)
        if img:
            alt, src, caption = img.groups()
            cap = f"<figcaption>{inline(caption)}</figcaption>" if caption else ""
            tag = f'<img src="{html.escape(src)}" alt="{html.escape(alt)}" loading="lazy">'
            if linked:
                tag = f'<a href="{html.escape(linked.group(2))}" target="_blank" rel="noopener">{tag}</a>'
            out.append(f"<figure>{tag}{cap}</figure>")
        elif all(re.match(r"\d+\. ", l.strip()) for l in block.splitlines()):
            lis = "".join(f"<li>{inline(re.sub(r'^\d+\. ', '', l.strip()))}</li>" for l in block.splitlines())
            out.append(f"<ol>{lis}</ol>")
        elif block.startswith("### "):
            out.append(f"<h3>{inline(block[4:])}</h3>")
        elif block.startswith("## "):
            out.append(f"<h2>{inline(block[3:])}</h2>")
        elif block.startswith(">"):
            quote = " ".join(l.lstrip("> ").strip() for l in block.splitlines())
            out.append(f"<blockquote>{inline(quote)}</blockquote>")
        else:
            out.append(f"<p>{'<br>'.join(inline(l.strip()) for l in block.splitlines())}</p>")
    return "\n".join("    " + line for line in out)


def parse(path):
    m = re.match(r"﻿?---\s*\n(.*?)\n---\s*\n(.*)", path.read_text(encoding="utf-8"), re.S)
    if not m:
        sys.exit(f"{path.name}: missing the --- header block at the top")
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip()
    for key in ("title", "date", "summary"):
        if not meta.get(key):
            sys.exit(f"{path.name}: header is missing '{key}:'")
    try:
        date = datetime.date.fromisoformat(meta["date"])
    except ValueError:
        sys.exit(f"{path.name}: date must look like 2026-10-21")
    slug = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", path.stem)
    return dict(meta, date=date, slug=slug, body=m.group(2))


def fill(template, **values):
    for k, v in values.items():
        template = template.replace("{{" + k + "}}", v)
    return template


def write_sitemap(posts):
    urls = [(SITE + path, None) for path in STATIC_PAGES]
    urls.append((SITE + "/letters/", posts[0]["date"].isoformat() if posts else None))
    urls += [(f"{SITE}/letters/{p['slug']}/", p["date"].isoformat()) for p in posts]
    rows = "\n".join(
        f"  <url><loc>{u}</loc>" + (f"<lastmod>{d}</lastmod>" if d else "") + "</url>" for u, d in urls
    )
    (ROOT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + rows + "\n</urlset>\n",
        encoding="utf-8",
    )


def write_feed(posts):
    items = "\n".join(
        f"""    <item>
      <title>{html.escape(p['title'], quote=False)}</title>
      <link>{SITE}/letters/{p['slug']}/</link>
      <guid>{SITE}/letters/{p['slug']}/</guid>
      <pubDate>{email.utils.format_datetime(datetime.datetime.combine(p['date'], datetime.time(9), datetime.timezone.utc))}</pubDate>
      <description>{html.escape(p['summary'], quote=False)}</description>
    </item>"""
        for p in posts
    )
    (ROOT / "feed.xml").write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Hervé Ky letters</title>
    <link>{SITE}/letters/</link>
    <description>Short, practical writing on fundraising, financial models and running a company.</description>
{items}
  </channel>
</rss>
""",
        encoding="utf-8",
    )


def main():
    posts = sorted((parse(p) for p in POSTS.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]-*.md")), key=lambda p: p["date"], reverse=True)
    post_tpl = (TPL / "post.template.html").read_text(encoding="utf-8")
    index_tpl = (TPL / "index.template.html").read_text(encoding="utf-8")

    slugs = {p["slug"] for p in posts}
    for d in LETTERS.iterdir():  # drop pages for deleted posts
        if d.is_dir() and d.name not in slugs:
            shutil.rmtree(d)

    items = []
    for p in posts:
        (LETTERS / p["slug"]).mkdir(parents=True, exist_ok=True)
        (LETTERS / p["slug"] / "index.html").write_text(fill(
            post_tpl,
            TITLE=html.escape(p["title"]),
            SUMMARY=html.escape(p["summary"]),
            DATE_LONG=f"{p['date'].day} {p['date']:%B %Y}",
            DATE_ISO=p["date"].isoformat(),
            URL=f"{SITE}/letters/{p['slug']}/",
            JSON_TITLE=json.dumps(p["title"], ensure_ascii=False),
            JSON_SUMMARY=json.dumps(p["summary"], ensure_ascii=False),
            CONTENT=render(p["body"]),
        ), encoding="utf-8")
        items.append(f'''    <a class="post fade-in" href="/letters/{p['slug']}/">
      <p class="post-meta">{p['date'].day} {p['date']:%b %Y}</p>
      <h2 class="post-title">{html.escape(p['title'], quote=False)}</h2>
      <p class="post-summary">{html.escape(p['summary'], quote=False)}</p>
    </a>''')
    (LETTERS / "index.html").write_text(fill(index_tpl, POSTS="\n".join(items)), encoding="utf-8")
    write_sitemap(posts)
    write_feed(posts)
    print(f"Built {len(posts)} post(s)")


main()
