"""Assemble the moodboard page from the src/ parts.

Run:  python moodboards/src/build.py [preview_dir]

Writes two files:
  moodboards/index.html     complete standalone page (doctype, charset, mobile viewport).
                            Serve the moodboards/ folder (VS Code, tunnel, any web host) and open this.
  moodboards/artifact.html  the same content without the document wrapper, for the claude.ai artifact,
                            which adds its own wrapper when published.
With preview_dir, also copies index.html plus assets/ and photos/ there for local testing.
"""
import glob, os, shutil, sys

SRC = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SRC)

parts = ["00-head.html", "01-overview.html", "02-pre.html"]
parts += sorted(os.path.basename(p) for p in glob.glob(os.path.join(SRC, "b[0-9][0-9].html")))
parts += ["99-router.html"]

def read(p):
    return open(os.path.join(SRC, p), encoding="utf-8").read()

body = "\n".join(read(p) for p in parts)
head_part = read(parts[0])                      # title, fonts, styles
rest = "\n".join(read(p) for p in parts[1:])    # markup and scripts

# Standalone document: everything the artifact host would otherwise add.
doc = (
    '<!doctype html>\n<html lang="en">\n<head>\n'
    '<meta charset="utf-8">\n'
    '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
    '<meta name="theme-color" content="#0E1216">\n'
    '<style>:root{color-scheme:light}body{margin:0;font:14px system-ui,sans-serif}'
    'img{max-width:100%}[hidden]{display:none!important}</style>\n'
    + head_part + '\n</head>\n<body>\n' + rest + '\n</body>\n</html>\n'
)

with open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8") as f:
    f.write(doc)
with open(os.path.join(ROOT, "artifact.html"), "w", encoding="utf-8") as f:
    f.write(body)
print("index.html + artifact.html:", len(body) // 1024, "KB from", len(parts), "parts")

if len(sys.argv) > 1:
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    shutil.copy(os.path.join(ROOT, "index.html"), os.path.join(out, "index.html"))
    for d in ("assets", "photos"):
        dst = os.path.join(out, d)
        if os.path.exists(dst):
            shutil.rmtree(dst)
        shutil.copytree(os.path.join(ROOT, d), dst, ignore=shutil.ignore_patterns("_raw", "soulski-logo.png"))
    print("preview written to", out)
