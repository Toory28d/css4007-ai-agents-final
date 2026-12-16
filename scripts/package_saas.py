"""Package only the files needed for a clean SupportFlow SaaS demonstration."""
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]
FILES = """
Dockerfile .dockerignore requirements.txt requirements-saas.txt compose.saas.yaml
saas.py tenancy.py app.py agent.py ai_chat.py business.py autopilot.py telegram_demo.py
retrieval.py dialogue.py catalog.py scripts/init_saas.py tests/saas_smoke.py
static/app.js static/chat.html static/index.html static/settings.js static/style.css
static/widget.js static/login.html static/owner.html
data/knowledge.json data/sulpak_catalog_seed.json data/sulpak_knowledge.json
""".split()

if __name__ == '__main__':
    target = ROOT / 'supportflow-saas.tar.gz'
    with tarfile.open(target,'w:gz') as bundle:
        for name in FILES:
            path = ROOT / name
            if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT):
                raise ValueError(name)
            bundle.add(path,arcname=name,recursive=False)
    with tarfile.open(target) as bundle:
        assert bundle.getnames() == FILES
    print(target, target.stat().st_size)
