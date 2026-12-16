"""Run the independent Sulpak public-policy demo in its own SQLite DB."""
import json
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'data' / 'supportflow_sulpak_demo.sqlite3'
KNOWLEDGE = ROOT / 'data' / 'sulpak_knowledge.json'
FIELDS = ('title','category','keywords','body','reply_ru','reply_kk','reply_en')

def main():
    os.environ['MODE'] = 'demo'
    os.environ['SULPAK_CATALOG'] = 'true'
    import shutil
    catalog = ROOT / 'data' / 'sulpak_catalog.json'
    if not catalog.exists():
        shutil.copyfile(ROOT / 'data' / 'sulpak_catalog_seed.json', catalog)
    os.environ['DB_PATH'] = str(DB)
    docs = json.loads(KNOWLEDGE.read_text(encoding='utf-8'))
    DB.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(DB) as conn:
        conn.execute('''CREATE TABLE IF NOT EXISTS docs(id INTEGER PRIMARY KEY,
            title TEXT NOT NULL, category TEXT NOT NULL, keywords TEXT NOT NULL,
            body TEXT NOT NULL, reply_ru TEXT, reply_kk TEXT, reply_en TEXT)''')
        count = conn.execute('SELECT COUNT(*) FROM docs').fetchone()[0]
        if count == 0:
            conn.executemany('INSERT INTO docs(title,category,keywords,body,reply_ru,reply_kk,reply_en) VALUES(?,?,?,?,?,?,?)',
                             [tuple(d.get(k) for k in FIELDS) for d in docs])
            print(f'Imported {len(docs)} public-policy passages into {DB.name}')
        else:
            print(f'Reusing {count} existing documents in {DB.name}; nothing overwritten.')
    print('Independent educational demo; not an official Sulpak service. Telegram demo may send automatic low-risk or operator-approved messages if enabled.')
    import uvicorn
    uvicorn.run('app:app',host='127.0.0.1',port=8000)

if __name__ == '__main__':
    main()
