"""Check relative Markdown links from the repository root."""
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit

tracked = subprocess.check_output(["git", "ls-files", "-z"], text=True).split("\0")
files = {Path(name).resolve() for name in tracked if name}
documents = [Path(name) for name in tracked if name.endswith(".md")]
checked = 0
broken = []
for document in documents:
    for link in re.findall(r"\]\(([^)]+)\)", document.read_text(encoding="utf-8")):
        url = urlsplit(link)
        if url.scheme or url.netloc:
            continue
        checked += 1
        path = document.parent / unquote(url.path) if url.path else document
        if not path.exists() or (path.is_file() and path.resolve() not in files):
            broken.append((document, link))
        elif url.fragment and path.suffix == ".md":
            headings = re.findall(r"^#+ (.+)$", path.read_text(encoding="utf-8"), re.MULTILINE)
            anchors = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
            if unquote(url.fragment) not in anchors:
                broken.append((document, link))
for document, link in broken:
    print(f"{document} -> {link}")
print(f"{checked} local links checked, {len(broken)} broken")
raise SystemExit(bool(broken))
