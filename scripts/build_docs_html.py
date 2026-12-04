#!/usr/bin/env python3
"""가이드(마크다운)를 보기 좋은 HTML 로 만든다 → docs-html/ (git 에는 올리지 않음, .gitignore).

사용법 (리포 루트에서):
    uv run --no-project --with markdown --with pygments python scripts/build_docs_html.py

결과: docs-html/index.html 을 브라우저로 열면 된다. 인터넷 연결 없이 열린다(CSS 내장, 외부 파일 없음).
문서 사이 링크(.md, .md#앵커)는 .html 로 바뀌고, 리포 안의 다른 파일(예: jumphost.yaml)로 가는 링크는 원본 파일을 가리킨다.
"""
from __future__ import annotations

import html
import os
import re
import shutil
import sys
from pathlib import Path

try:
    import markdown
    from pygments.formatters import HtmlFormatter
except ImportError:
    sys.exit("markdown, pygments 가 필요합니다:\n"
             "  uv run --no-project --with markdown --with pygments python scripts/build_docs_html.py")

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs-html"

# 왼쪽 메뉴 순서: (그룹, [(원본 md, 메뉴 이름)])
NAV: list[tuple[str, list[tuple[str, str]]]] = [
    ("시작", [("README.md", "AWSome AI Gateway")]),
    ("배포", [
        ("guides/00-overview.md", "0. 전체 그림과 비용"),
        ("guides/01-prerequisites-jumphost.md", "1. 작업 서버 (VDI 권장)"),
        ("guides/01-prerequisites-windows.md", "1. 도구 설치 — Windows"),
        ("guides/01-prerequisites-macos.md", "1. 도구 설치 — macOS"),
        ("guides/01-prerequisites-linux.md", "1. 도구 설치 — Linux"),
        ("guides/02-configure.md", "2. 설정 파일 작성"),
        ("guides/02-domain-options.md", "2-A. 도메인이 없을 때"),
        ("guides/03-deploy.md", "3. 인프라 + 서비스 배포"),
        ("guides/04-first-admin.md", "4. 첫 관리자 · 팀 예산"),
    ]),
    ("사용자", [
        ("guides/05-connect-claude-code.md", "5. 사용자 PC 연결"),
        ("guides/06-connect-cowork.md", "6. Cowork 설치 파일 (선택)"),
    ]),
    ("운영", [
        ("guides/07-operations.md", "7. 운영"),
        ("guides/08-teardown.md", "8. 삭제"),
        ("guides/troubleshooting.md", "문제 해결"),
    ]),
    ("참고", [
        ("deployment/README.md", "deployment/ 폴더 안내"),
        ("legacy/README.md", "legacy/ (원본 도구)"),
        ("docs/legacy/README.md", "docs/legacy/ (원본 문서)"),
    ]),
]


def slugify(value: str, separator: str = "-") -> str:
    """GitHub 와 같은 앵커 규칙: 소문자, 문자·숫자·_·-·공백만 남기고, 공백은 '-'."""
    value = re.sub(r"<[^>]+>", "", value).strip().lower()
    value = re.sub(r"[^\w\- ]", "", value)
    return value.replace(" ", separator)


def out_path(md_rel: str) -> Path:
    if md_rel == "README.md":
        return OUT / "index.html"
    return OUT / Path(md_rel).with_suffix(".html")


MD_SET = {m for _, items in NAV for m, _ in items}


def rewrite_links(body: str, src_md: Path, dst_html: Path) -> str:
    """href 를 사이트 구조에 맞게 바꾼다."""

    def fix(m: re.Match) -> str:
        href = html.unescape(m.group(2))
        if re.match(r"^[a-z]+:|^#|^//", href):
            return m.group(0)
        path, _, frag = href.partition("#")
        target = (src_md.parent / path).resolve()
        try:
            rel = target.relative_to(ROOT).as_posix()
        except ValueError:
            return m.group(0)
        if rel in MD_SET:
            new = os.path.relpath(out_path(rel), dst_html.parent).replace(os.sep, "/")
        elif target.is_dir():
            new = os.path.relpath(target, dst_html.parent).replace(os.sep, "/") + "/"
        else:
            # 리포 안의 다른 파일(.yaml, .md 등) → 원본 파일
            new = os.path.relpath(target, dst_html.parent).replace(os.sep, "/")
        if frag:
            new += "#" + frag
        return f'{m.group(1)}"{html.escape(new, quote=True)}"'

    return re.sub(r'(href=)"([^"]+)"', fix, body)


CSS = r"""
:root{--bg:#ffffff;--fg:#1f2328;--muted:#59636e;--line:#d1d9e0;--soft:#f6f8fa;--accent:#0969da;
--side:#f6f8fa;--code:#f6f8fa;--warn-bg:#fff8c5;--warn-line:#d4a72c;--note-bg:#ddf4ff;--note-line:#54aeff}
@media (prefers-color-scheme:dark){:root{--bg:#0d1117;--fg:#e6edf3;--muted:#9198a1;--line:#3d444d;--soft:#151b23;
--accent:#4493f8;--side:#010409;--code:#151b23;--warn-bg:#272115;--warn-line:#9e6a03;--note-bg:#121d2f;--note-line:#1f6feb}}
*{box-sizing:border-box}
html{scroll-padding-top:16px}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.7 -apple-system,BlinkMacSystemFont,"Segoe UI","Malgun Gothic",
"Apple SD Gothic Neo","Noto Sans KR",sans-serif}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
.layout{display:grid;grid-template-columns:270px minmax(0,1fr) 230px;min-height:100vh}
nav.side{background:var(--side);border-right:1px solid var(--line);padding:20px 14px;position:sticky;top:0;height:100vh;overflow:auto}
nav.side .brand{font-weight:700;font-size:16px;margin:0 6px 14px}
nav.side .grp{font-size:12px;font-weight:700;color:var(--muted);text-transform:uppercase;letter-spacing:.04em;margin:18px 6px 6px}
nav.side a{display:block;padding:5px 8px;border-radius:6px;color:var(--fg);font-size:14px}
nav.side a:hover{background:var(--soft);text-decoration:none}
nav.side a.on{background:var(--accent);color:#fff;font-weight:600}
main{padding:32px 48px 80px;max-width:1000px;width:100%}
aside.toc{position:sticky;top:0;height:100vh;overflow:auto;padding:32px 16px;border-left:1px solid var(--line);font-size:13px}
aside.toc .t{font-weight:700;color:var(--muted);margin-bottom:8px}
aside.toc ul{list-style:none;margin:0;padding:0}aside.toc ul ul{padding-left:12px}
aside.toc a{color:var(--muted);display:block;padding:2px 0}aside.toc a:hover{color:var(--accent)}
h1,h2,h3,h4{line-height:1.35;margin:1.6em 0 .6em}
h1{font-size:2em;margin-top:0;padding-bottom:.3em;border-bottom:1px solid var(--line)}
h2{font-size:1.45em;padding-bottom:.25em;border-bottom:1px solid var(--line)}
h3{font-size:1.2em}
.hl{opacity:0;margin-left:6px;font-weight:400;color:var(--muted)}h1:hover .hl,h2:hover .hl,h3:hover .hl,h4:hover .hl{opacity:1}
code{font:13px/1.5 ui-monospace,SFMono-Regular,Consolas,"D2Coding",monospace;background:var(--code);border-radius:5px;padding:.15em .4em}
pre{background:var(--code);border:1px solid var(--line);border-radius:8px;padding:14px 16px;overflow:auto;position:relative}
pre code{background:none;padding:0;font-size:13px;line-height:1.55}
.codehilite{background:var(--code)!important;border-radius:8px;margin:1em 0}
.codehilite pre{margin:0}
button.copy{position:absolute;top:8px;right:8px;font-size:12px;padding:3px 9px;border:1px solid var(--line);border-radius:6px;
background:var(--bg);color:var(--muted);cursor:pointer;opacity:0;transition:opacity .15s}
pre:hover button.copy{opacity:1}
table{border-collapse:collapse;display:block;overflow:auto;margin:1em 0;font-size:14px}
th,td{border:1px solid var(--line);padding:7px 12px;vertical-align:top}
th{background:var(--soft);font-weight:600;text-align:left}
tr:nth-child(2n) td{background:color-mix(in srgb,var(--soft) 60%,transparent)}
blockquote{margin:1em 0;padding:10px 16px;border-left:4px solid var(--note-line);background:var(--note-bg);border-radius:0 8px 8px 0}
blockquote.warn{border-left-color:var(--warn-line);background:var(--warn-bg)}
blockquote p:first-child{margin-top:0}blockquote p:last-child{margin-bottom:0}
hr{border:0;border-top:1px solid var(--line);margin:2em 0}
img{max-width:100%}
.foot{margin-top:60px;padding-top:16px;border-top:1px solid var(--line);color:var(--muted);font-size:13px}
.menu-btn{display:none}
@media (max-width:1200px){.layout{grid-template-columns:250px minmax(0,1fr)}aside.toc{display:none}}
@media (max-width:820px){.layout{display:block}nav.side{position:fixed;left:0;top:0;width:280px;z-index:10;transform:translateX(-100%);
transition:transform .2s;box-shadow:0 0 24px rgba(0,0,0,.25)}nav.side.open{transform:none}main{padding:56px 18px 60px}
.menu-btn{display:block;position:fixed;top:10px;left:10px;z-index:11;padding:6px 12px;border:1px solid var(--line);border-radius:8px;
background:var(--bg);color:var(--fg)}}
@media print{nav.side,aside.toc,.menu-btn,button.copy{display:none}.layout{display:block}main{max-width:none;padding:0}}
"""

JS = r"""
document.querySelectorAll('pre').forEach(p=>{const b=document.createElement('button');b.className='copy';b.textContent='복사';
b.onclick=()=>{navigator.clipboard.writeText(p.innerText.replace(/\n?복사$/,'')).then(()=>{b.textContent='복사됨';setTimeout(()=>b.textContent='복사',1200)})};p.appendChild(b)});
document.querySelectorAll('blockquote').forEach(q=>{if(/^\s*(⚠️|🔴)/.test(q.textContent))q.classList.add('warn')});
const m=document.querySelector('.menu-btn');if(m)m.onclick=()=>document.querySelector('nav.side').classList.toggle('open');
"""


def page(title: str, nav_html: str, body: str, toc: str) -> str:
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} — AWSome AI Gateway</title>
<style>{CSS}{HtmlFormatter(style="default").get_style_defs(".codehilite")}
@media (prefers-color-scheme:dark){{{HtmlFormatter(style="github-dark" if "github-dark" in _styles() else "monokai").get_style_defs(".codehilite")}}}
</style></head>
<body><button class="menu-btn">☰ 메뉴</button>
<div class="layout">
<nav class="side">{nav_html}</nav>
<main>{body}<div class="foot">이 페이지는 <code>scripts/build_docs_html.py</code> 가 마크다운 원본에서 만들었습니다. 고칠 때는 원본 <code>.md</code> 를 고치고 다시 생성하세요.</div></main>
<aside class="toc"><div class="t">이 문서의 목차</div>{toc}</aside>
</div><script>{JS}</script></body></html>"""


def _styles() -> list[str]:
    from pygments.styles import get_all_styles
    return list(get_all_styles())


def build() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    count = 0
    for _, items in NAV:
        for md_rel, label in items:
            src = ROOT / md_rel
            if not src.exists():
                print(f"  (없음, 건너뜀) {md_rel}")
                continue
            dst = out_path(md_rel)
            dst.parent.mkdir(parents=True, exist_ok=True)

            md = markdown.Markdown(extensions=[
                "tables", "fenced_code", "sane_lists", "attr_list",
                "codehilite", "toc",
            ], extension_configs={
                "codehilite": {"guess_lang": False, "css_class": "codehilite"},
                "toc": {"slugify": slugify, "permalink": "#", "permalink_class": "hl", "toc_depth": "2-3"},
            })
            text = src.read_text(encoding="utf-8")
            body = md.convert(text)
            body = rewrite_links(body, src, dst)
            title = re.search(r"^#\s+(.+)$", text, re.M)
            title = title.group(1).strip() if title else label

            groups = []
            for g, its in NAV:
                links = []
                for m2, l2 in its:
                    if not (ROOT / m2).exists():
                        continue
                    href = os.path.relpath(out_path(m2), dst.parent).replace(os.sep, "/")
                    on = ' class="on"' if m2 == md_rel else ""
                    links.append(f'<a href="{href}"{on}>{html.escape(l2)}</a>')
                groups.append(f'<div class="grp">{g}</div>' + "".join(links))
            home = os.path.relpath(out_path("README.md"), dst.parent).replace(os.sep, "/")
            nav_html = f'<div class="brand"><a href="{home}">AWSome AI Gateway</a></div>' + "".join(groups)

            dst.write_text(page(title, nav_html, body, md.toc), encoding="utf-8")
            count += 1
            print(f"  {md_rel} → {dst.relative_to(ROOT).as_posix()}")
    print(f"\n✅ {count}개 문서 → {OUT.relative_to(ROOT).as_posix()}/index.html 을 브라우저로 여세요")


if __name__ == "__main__":
    build()
