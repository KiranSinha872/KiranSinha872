#!/usr/bin/env python3
"""
scripts/discover_tech_stack.py

Scans KiranSinha872's non-fork GitHub repositories for genuinely used technologies
(verified via source imports, config files, or source extensions), merges only
missing entries into scripts/tech_inventory.json, downloads missing Simple Icons
SVGs into assets/logos/, and updates the <!-- TECH_STACK_START --> block in README.md.
"""

import argparse
import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(SCRIPT_DIR)
INVENTORY_FILE = os.path.join(SCRIPT_DIR, "tech_inventory.json")
LOGOS_DIR = os.path.join(REPO_DIR, "assets", "logos")
README_FILE = os.path.join(REPO_DIR, "README.md")
TECH_START_MARKER = "<!-- TECH_STACK_START -->"
TECH_END_MARKER = "<!-- TECH_STACK_END -->"

# Catalog of discoverable technologies with verification rules.
# Existing README technologies are preserved in tech_inventory.json and skipped if already listed.
TECH_CATALOG = [
    {
        "name": "TypeScript", "category": "Programming Languages",
        "url": "https://www.typescriptlang.org", "slug": "typescript", "color": "3178C6",
        "config_files": {"tsconfig.json"}, "extensions": {".ts", ".tsx"},
    },
    {
        "name": "EJS", "category": "Frontend Development",
        "url": "https://ejs.co", "slug": "ejs", "color": "B4CA65",
        "npm": {"ejs"}, "extensions": {".ejs"},
        "import_patterns": [r"['\"]ejs['\"]"],
    },
    {
        "name": "React Router", "category": "Frontend Development",
        "url": "https://reactrouter.com", "slug": "reactrouter", "color": "CA4245",
        "npm": {"react-router", "react-router-dom"},
        "import_patterns": [r"from\s+['\"]react-router(?:-dom)?['\"]"],
    },
    {
        "name": "Framer Motion", "category": "Frontend Development",
        "url": "https://www.framer.com/motion/", "slug": "framer", "color": "0055FF",
        "npm": {"framer-motion"},
        "import_patterns": [r"from\s+['\"]framer-motion['\"]"],
    },
    {
        "name": "Redux", "category": "Frontend Development",
        "url": "https://redux.js.org", "slug": "redux", "color": "764ABC",
        "npm": {"@reduxjs/toolkit", "react-redux", "redux"},
        "import_patterns": [r"from\s+['\"](?:@reduxjs/toolkit|react-redux|redux)['\"]"],
    },
    {
        "name": "JWT", "category": "Backend Development",
        "url": "https://jwt.io", "slug": "jsonwebtokens", "dark_light": True, "icon_base": "jwt",
        "npm": {"jsonwebtoken", "jose"},
        "import_patterns": [r"['\"](?:jsonwebtoken|jose)['\"]"],
    },
    {
        "name": "Pydantic", "category": "Backend Development",
        "url": "https://docs.pydantic.dev", "slug": "pydantic", "color": "E92063",
        "pypi": {"pydantic"},
        "import_patterns": [r"(?:from|import)\s+pydantic\b"],
    },
    {
        "name": "Redis", "category": "Databases & Storage",
        "url": "https://redis.io", "slug": "redis", "color": "FF4438",
        "npm": {"redis", "ioredis"}, "pypi": {"redis"},
        "import_patterns": [r"['\"](?:redis|ioredis)['\"]", r"(?:from|import)\s+redis\b"],
    },
    {
        "name": "Prisma", "category": "Databases & Storage",
        "url": "https://www.prisma.io", "slug": "prisma", "dark_light": True,
        "npm": {"@prisma/client", "prisma"},
        "import_patterns": [r"['\"]@prisma/client['\"]"],
    },
    {
        "name": "Mongoose", "category": "Databases & Storage",
        "url": "https://mongoosejs.com", "slug": "mongoose", "color": "AA2929",
        "npm": {"mongoose"},
        "import_patterns": [r"['\"]mongoose['\"]"],
    },
    {
        "name": "Firebase", "category": "Databases & Storage",
        "url": "https://firebase.google.com", "slug": "firebase", "color": "DD2C00",
        "npm": {"firebase", "firebase-admin"}, "config_files": {"firebase.json"},
        "import_patterns": [r"['\"]firebase(?:/app|-admin)?['\"]"],
    },
    {
        "name": "GraphQL", "category": "APIs & Real-Time",
        "url": "https://graphql.org", "slug": "graphql", "color": "E10098",
        "npm": {"graphql", "@apollo/server", "@apollo/client"},
        "import_patterns": [r"['\"](?:graphql|@apollo/server|@apollo/client)['\"]"],
    },
    {
        "name": "Pandas", "category": "AI & Generative AI",
        "url": "https://pandas.pydata.org", "slug": "pandas", "dark_light": True,
        "pypi": {"pandas"},
        "import_patterns": [r"(?:from|import)\s+pandas\b"],
    },
    {
        "name": "NumPy", "category": "AI & Generative AI",
        "url": "https://numpy.org", "slug": "numpy", "color": "013243", "dark_light": True,
        "pypi": {"numpy"},
        "import_patterns": [r"(?:from|import)\s+numpy\b"],
    },
    {
        "name": "PyTorch", "category": "AI & Generative AI",
        "url": "https://pytorch.org", "slug": "pytorch", "color": "EE4C2C",
        "pypi": {"torch"},
        "import_patterns": [r"(?:from|import)\s+torch\b"],
    },
    {
        "name": "Scikit-learn", "category": "AI & Generative AI",
        "url": "https://scikit-learn.org", "slug": "scikitlearn", "color": "F7931E",
        "pypi": {"scikit-learn"},
        "import_patterns": [r"(?:from|import)\s+sklearn\b"],
    },
    {
        "name": "Jupyter", "category": "AI & Generative AI",
        "url": "https://jupyter.org", "slug": "jupyter", "color": "F37626",
        "extensions": {".ipynb"},
    },
    {
        "name": "Vite", "category": "Developer Tools",
        "url": "https://vite.dev", "slug": "vite", "color": "646CFF",
        "npm": {"vite"}, "config_files": {"vite.config.js", "vite.config.ts", "vite.config.mjs"},
    },
    {
        "name": "ESLint", "category": "Developer Tools",
        "url": "https://eslint.org", "slug": "eslint", "color": "4B32C3",
        "npm": {"eslint"}, "config_files": {"eslint.config.js", "eslint.config.mjs", ".eslintrc.json"},
    },
    {
        "name": "Docker", "category": "Cloud & Deployment",
        "url": "https://www.docker.com", "slug": "docker", "color": "2496ED",
        "config_files": {"dockerfile", "docker-compose.yml", "docker-compose.yaml"},
    },
    {
        "name": "Vercel", "category": "Cloud & Deployment",
        "url": "https://vercel.com", "slug": "vercel", "dark_light": True,
        "config_files": {"vercel.json"},
    },
    {
        "name": "GitHub Actions", "category": "Cloud & Deployment",
        "url": "https://github.com/features/actions", "slug": "githubactions", "color": "2088FF",
        "path_prefixes": {".github/workflows/"},
    },
]

def _gh_api(path):
    url = f"https://api.github.com/{path.lstrip('/')}"
    headers = {"User-Agent": "KiranSinha872-Tech-Discoverer", "Accept": "application/vnd.github+json"}
    token = os.environ.get("GH_PAT") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))

def _read_repo_file(username, repo, path):
    data = _gh_api(f"repos/{username}/{repo}/contents/{urllib.parse.quote(path)}")
    if isinstance(data, dict) and "content" in data:
        return base64.b64decode(data["content"]).decode("utf-8", errors="replace")
    return ""

def load_inventory(path=INVENTORY_FILE):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def save_inventory(inv, path=INVENTORY_FILE):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(inv, f, indent=2)

def ensure_logo(spec, logos_dir=LOGOS_DIR):
    """Download Simple Icons SVG(s) into assets/logos/ if missing. Returns icon fields."""
    os.makedirs(logos_dir, exist_ok=True)
    slug = spec["slug"]
    base = spec.get("icon_base", slug)
    if spec.get("dark_light"):
        dark_rel = f"assets/logos/{base}-dark.svg"
        light_rel = f"assets/logos/{base}-light.svg"
        for suffix, color, rel in [("dark", "000000", dark_rel), ("light", "FFFFFF", light_rel)]:
            abs_p = os.path.join(REPO_DIR, rel)
            if not os.path.exists(abs_p) or os.path.getsize(abs_p) == 0:
                _download_svg(f"https://cdn.simpleicons.org/{slug}/{color}", abs_p)
        return {"icon_light": light_rel, "icon_dark": dark_rel}
    rel = f"assets/logos/{base}.svg"
    abs_p = os.path.join(REPO_DIR, rel)
    if not os.path.exists(abs_p) or os.path.getsize(abs_p) == 0:
        _download_svg(f"https://cdn.simpleicons.org/{slug}/{spec['color']}", abs_p)
    return {"icon": rel}

def _download_svg(url, dest):
    req = urllib.request.Request(url, headers={"User-Agent": "KiranSinha872-Tech-Discoverer"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        svg = resp.read()
    if b"<svg" not in svg:
        raise ValueError(f"Invalid SVG from {url}")
    with open(dest, "wb") as f:
        f.write(svg)

def scan_repo_for_tech(username, repo_name, default_branch="main", existing_names=None):
    """Return list of (catalog_spec, evidence_str) verified in repo_name."""
    existing_names = {n.lower() for n in (existing_names or set())}
    try:
        tree = _gh_api(f"repos/{username}/{repo_name}/git/trees/{default_branch}?recursive=1")
    except urllib.error.HTTPError as e:
        if e.code in (404, 409):
            return []
        raise
    blobs = [
        t["path"] for t in tree.get("tree", [])
        if t.get("type") == "blob" and "node_modules/" not in t["path"] and ".venv/" not in t["path"]
    ]

    npm_deps, pypi_deps = set(), set()
    config_bases = {p.split("/")[-1].lower() for p in blobs}
    exts = {("." + p.rsplit(".", 1)[-1].lower()) for p in blobs if "." in p}
    src_paths = [p for p in blobs if p.endswith((".js", ".jsx", ".ts", ".tsx", ".mjs", ".py"))][:25]

    for p in blobs:
        base = p.split("/")[-1].lower()
        if base == "package.json":
            try:
                pkg = json.loads(_read_repo_file(username, repo_name, p))
                for sec in ("dependencies", "devDependencies"):
                    npm_deps.update(pkg.get(sec, {}).keys())
            except Exception:
                pass
        elif base.startswith("requirements") and base.endswith(".txt"):
            for line in _read_repo_file(username, repo_name, p).splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    pypi_deps.add(re.split(r"[=<>~!\[]", line)[0].strip().lower())

    source_cache = {}
    def _has_import(patterns):
        for sp in src_paths:
            if sp not in source_cache:
                try:
                    source_cache[sp] = _read_repo_file(username, repo_name, sp)
                except Exception:
                    source_cache[sp] = ""
            txt = source_cache[sp]
            if any(re.search(pat, txt) for pat in patterns):
                return sp
        return None

    discovered = []
    for spec in TECH_CATALOG:
        if spec["name"].lower() in existing_names:
            continue
        cfg_hit = next((c for c in spec.get("config_files", set()) if c in config_bases), None)
        prefix_hit = next((px for px in spec.get("path_prefixes", set()) if any(p.startswith(px) for p in blobs)), None)
        ext_hit = next((e for e in spec.get("extensions", set()) if e in exts), None)
        dep_hit = bool((spec.get("npm", set()) & npm_deps) or (spec.get("pypi", set()) & pypi_deps))

        if cfg_hit:
            discovered.append((spec, f"{repo_name} ({cfg_hit})"))
        elif prefix_hit:
            discovered.append((spec, f"{repo_name} ({prefix_hit}*)"))
        elif ext_hit and not spec.get("npm") and not spec.get("pypi"):
            discovered.append((spec, f"{repo_name} (*{ext_hit})"))
        elif dep_hit:
            patterns = spec.get("import_patterns")
            if not patterns:
                discovered.append((spec, f"{repo_name} (config/dep)"))
            else:
                src_file = _has_import(patterns)
                if src_file:
                    discovered.append((spec, f"{repo_name} ({src_file})"))
    return discovered

def _render_tech_item(tech):
    name = tech["name"]
    if tech.get("chip"):
        return f"<code>{name}</code>"
    url = tech["url"]
    if "icon_light" in tech and "icon_dark" in tech:
        img = (
            f'<picture><source media="(prefers-color-scheme: dark)" srcset="{tech["icon_light"]}">'
            f'<img src="{tech["icon_dark"]}" width="36" height="36" alt="{name}"></picture>'
        )
    else:
        img = f'<img src="{tech["icon"]}" width="36" height="36" alt="{name}">'
    return (
        f'          <td align="center" valign="top" width="84">\n'
        f'            <a href="{url}" title="{name}">{img}</a><br>\n'
        f'            <sub><b>{name}</b></sub>\n'
        f'          </td>'
    )

def render_tech_stack_table(inventory):
    """Render a compact 2-column category table with logo-on-top, name-underneath cells."""
    categories = inventory["categories"]
    by_cat = {c: [] for c in categories}
    for tech in inventory["technologies"]:
        cat = tech["category"]
        if cat not in by_cat:
            by_cat[cat] = []
            categories.append(cat)
        by_cat[cat].append(tech)

    rows = ["<table>"]
    for i in range(0, len(categories), 2):
        chunk = categories[i:i + 2]
        rows.append("  <tr>")
        for cat in chunk:
            items = by_cat[cat]
            icons = [t for t in items if not t.get("chip")]
            chips = [t for t in items if t.get("chip")]
            colspan = ' colspan="2"' if len(chunk) == 1 else ""
            width = "100%" if len(chunk) == 1 else "50%"
            parts = [
                f'    <td width="{width}" valign="top"{colspan}>',
                f'      <p align="center"><strong>{cat}</strong></p>',
            ]
            if icons:
                parts.append('      <table align="center">')
                for j in range(0, len(icons), 4):
                    parts.append("        <tr>")
                    parts.extend(_render_tech_item(t) for t in icons[j:j + 4])
                    parts.append("        </tr>")
                parts.append("      </table>")
            if chips:
                parts.append('      <p align="center">' + "&nbsp; ".join(_render_tech_item(t) for t in chips) + "</p>")
            parts.append("    </td>")
            rows.extend(parts)
        rows.append("  </tr>")
    rows.append("</table>")
    return "\n".join(rows)

def update_readme_tech_stack(inventory, readme_path=README_FILE):
    """Replace only the TECH_STACK block in README.md."""
    with open(readme_path, "r", encoding="utf-8") as f:
        content = f.read()
    pattern = re.compile(rf"({re.escape(TECH_START_MARKER)})(.*?)({re.escape(TECH_END_MARKER)})", re.DOTALL)
    if not pattern.search(content):
        raise ValueError("TECH_STACK markers not found in README.md")
    rendered = render_tech_stack_table(inventory)
    updated = pattern.sub(rf"\1\n{rendered}\n\3", content, count=1)
    if updated != content:
        with open(readme_path, "w", encoding="utf-8") as f:
            f.write(updated)
        return True
    return False

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--username", default="KiranSinha872")
    parser.add_argument("--repo", help="Scan a single repo instead of all owner repos")
    parser.add_argument("--render-only", action="store_true", help="Only re-render README from tech_inventory.json")
    args = parser.parse_args()

    inv = load_inventory()
    if not args.render_only:
        existing = {t["name"].lower() for t in inv["technologies"]}
        if args.repo:
            repo_meta = _gh_api(f"repos/{args.username}/{args.repo}")
            repos = [] if repo_meta.get("fork") else [repo_meta]
        else:
            repos = [r for r in _gh_api(f"users/{args.username}/repos?per_page=100&type=owner") if not r.get("fork")]

        added = 0
        for r in repos:
            if r.get("size", 1) == 0:
                continue
            for spec, evidence in scan_repo_for_tech(args.username, r["name"], r.get("default_branch", "main"), existing):
                if spec["name"].lower() in existing:
                    continue
                icon_fields = ensure_logo(spec)
                entry = {"name": spec["name"], "category": spec["category"], "url": spec["url"], **icon_fields, "evidence": [evidence]}
                inv["technologies"].append(entry)
                existing.add(spec["name"].lower())
                added += 1
                print(f"[ADDED] {spec['name']} -> {spec['category']} ({evidence})")

        if added:
            save_inventory(inv)
        else:
            print("No new verified technologies discovered.")

    if update_readme_tech_stack(inv):
        print("Updated README.md Tech Stack section.")
    else:
        print("README.md Tech Stack already up to date.")

if __name__ == "__main__":
    main()
