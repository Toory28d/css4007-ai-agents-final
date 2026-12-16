"""Build a source archive from an explicit list, independent of git status."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
FILES = """
Dockerfile .dockerignore requirements.txt compose.pilot.yaml Caddyfile DEPLOY.md
app.py agent.py ai_chat.py business.py autopilot.py telegram_demo.py retrieval.py
dialogue.py catalog.py scripts/backup.py scripts/check_channels.py
static/app.js static/catalog.html static/chat.html static/index.html static/orders.html
static/settings.js static/style.css static/widget.js
data/knowledge.json data/sulpak_catalog_seed.json data/sulpak_knowledge.json
""".split()


if __name__ == '__main__':
    archive = ROOT / 'supportflow-pilot.zip'
    with ZipFile(archive, 'w', ZIP_DEFLATED) as output:
        for name in FILES:
            output.write(ROOT / name, name)
    with ZipFile(archive) as package:
        assert package.namelist() == FILES and package.testzip() is None
    print(archive, archive.stat().st_size)
