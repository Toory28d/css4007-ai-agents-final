"""Local sales demo. Telegram polling and real replies require --telegram."""
import os
import tempfile
import shutil
from pathlib import Path


GREETINGS = [
    dict(questions=['Привет', 'Привет 👋', 'Приветик', 'Здравствуй', 'Здравствуйте',
                    'Здрасьте', 'Доброе утро', 'Добрый день', 'Добрый вечер', 'Доброй ночи'],
         reply='Привет! 🌿 Подобрать букет или подсказать, как оформить заказ? Например, напишите «Что посоветуете до 15 000?»'),
    dict(questions=['Сәлем', 'Салем', 'Сәлеметсіз бе', 'Сәлеметсіздер ме', 'Қайырлы таң',
                    'Қайырлы күн', 'Қайырлы кеш'],
         reply='Сәлем! 🌿 Гүл шоғын таңдауға көмектесейін бе? Мысалы, «15 000 теңгеге дейін не ұсынасыз?» деп сұраңыз.'),
]


def main(port=8137, telegram=False, public=False, resume=None):
    telegram = telegram or public
    with tempfile.TemporaryDirectory(prefix='supportflow-preview-') as directory:
        os.environ.update(PYTHON_DOTENV_DISABLED='1', SUPPORTFLOW_PREVIEW='1', MODE='demo', OPERATOR_PASSWORD='',
                          ALLOW_EXTERNAL_LLM='false', TELEGRAM_DEMO_ENABLED='false',
                          RAG_MODE='lexical', SULPAK_CATALOG='false',
                          DB_PATH=str(Path(directory)/'preview.sqlite3'))
        if resume:
            shutil.copyfile(resume, os.environ['DB_PATH'])
        if telegram:
            from dotenv import dotenv_values
            env = dotenv_values(Path(__file__).with_name('.env'), interpolate=False)
            for name in ('TELEGRAM_BOT_TOKEN', 'TELEGRAM_DEMO_ALLOW_LLM', 'TELEGRAM_AUTO_REPLY'):
                os.environ[name] = env.get(name) or ''
            os.environ.update(TELEGRAM_DEMO_ENABLED='true', TELEGRAM_PUBLIC_ACCESS=str(public).lower(),
                              TELEGRAM_ALLOWED_CHAT_IDS='', TELEGRAM_PAIRING=str(not public).lower())
        import uvicorn
        import app
        from business import Profile
        app.save_business(Profile(
            name='Мята · цветочная мастерская', florist=True,
            greeting='Здравствуйте! Поможем выбрать букет. Спросите «Что посоветуете до 15000?» или «Как оформить заказ?»',
            channels=['web','telegram'] if telegram else ['web'], conversational_ai=True,
            products=[dict(name='Нежность · 7 тюльпанов',price=8500),
                      dict(name='Рассвет · 9 роз',price=12500),
                      dict(name='Сад · авторский букет',price=19500)],
            answers=[
                *GREETINGS,
                dict(questions=['Как заказать?', 'Как оформить заказ?', 'Привет, как оформить заказ?',
                                'Здравствуйте, как оформить заказ?', 'Как заказать букет?'],
                     reply='Напишите название букета и удобную дату. Флорист уточнит наличие и подтвердит заказ.'),
                dict(questions=['Тапсырысты қалай беруге болады?'],
                     reply='Гүл шоғының атауын және күнін жазыңыз. Флорист тапсырысты растайды.'),
                dict(questions=['Что посоветуете до {budget}?','Подбери букет до {budget} ₸'],
                     reply='Вот варианты в пределах вашего бюджета. Наличие уточнит флорист.'),
                dict(questions=['{budget} теңгеге дейін не ұсынасыз?'],
                     reply='Бюджетіңізге сай нұсқалар. Гүлдердің бар-жоғын флорист нақтылайды.')
            ]))
        uvicorn.run(app.app, host='127.0.0.1',port=port,access_log=False)


if __name__=='__main__':
    from argparse import ArgumentParser
    parser = ArgumentParser()
    parser.add_argument('--port', type=int, default=8137)
    parser.add_argument('--resume', type=Path, help='Copy a florist demo snapshot into the temporary database before loading the demo catalog')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--telegram', action='store_true', help='Pair one private Telegram chat')
    mode.add_argument('--public-telegram', action='store_true', help='Reply to all private Telegram chats with AI enabled by default')
    args = parser.parse_args()
    main(args.port, args.telegram, args.public_telegram, args.resume)
