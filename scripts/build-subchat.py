from pathlib import Path

src = Path("mini-apps/subchat-src")
tpl = (src / "template.html").read_text(encoding="utf-8")
css = (src / "styles.css").read_text(encoding="utf-8")
js = "\n".join((src / name).read_text(encoding="utf-8") for name in ["core.js", "rooms.js", "settings.js", "media.js"])

out = tpl.replace('  <link rel="stylesheet" href="styles.css" />\n', f"<style>\n{css}</style>\n")
scripts_block = (
    '  <script src="core.js"></script>\n'
    '  <script src="rooms.js"></script>\n'
    '  <script src="settings.js"></script>\n'
    '  <script src="media.js"></script>\n'
)
out = out.replace(scripts_block, f"<script>\n{js}</script>\n")
Path("mini-apps/subchat/index.html").write_text(out, encoding="utf-8")
print("Built mini-apps/subchat/index.html:", len(out.splitlines()), "lines")
