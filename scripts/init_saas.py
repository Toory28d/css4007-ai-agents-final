"""Generate a local, untracked configuration without importing demo credentials."""
import base64
from pathlib import Path
import secrets
import os

path = Path(__file__).resolve().parents[1]/'.env.saas'
if path.exists():
    print('Already configured')
else:
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as f:
        print('PG_PASSWORD='+secrets.token_hex(32), file=f)
        print('OWNER_PASSWORD='+secrets.token_urlsafe(24), file=f)
        print('BOT_ENCRYPTION_KEY='+base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(), file=f)
        print('PUBLIC_ORIGIN=http://localhost:8140\nGOOGLE_CLIENT_ID=\nSAAS_AI_ENABLED=false\nSAAS_OPENAI_KEY=\nSAAS_MODEL=gpt-6-luna',file=f)
    print('Created .env.saas')
