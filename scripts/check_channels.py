"""Read-only provider checks. Never print credentials, provider bodies or recipient IDs."""
from pathlib import Path
import os
import sys
import httpx
from dotenv import load_dotenv

def main():
    load_dotenv(Path(__file__).resolve().parents[1]/'.env')
    token = os.getenv('TELEGRAM_BOT_TOKEN')
    if token:
        try:
            for method in ('getMe','getWebhookInfo'):
                response = httpx.get(f'https://api.telegram.org/bot{token}/{method}',timeout=10)
                if response.status_code!=200:
                    print('Telegram',method,'HTTP',response.status_code)
                    break
                data=response.json()
                if method=='getMe':
                    print('Telegram bot authenticated:', bool(data.get('ok') and data['result'].get('is_bot')))
                else:
                    print('Telegram webhook registered:', bool(data['result'].get('url')))
        except Exception as error:
            print('Telegram check failed:',type(error).__name__)
            return 1
    else:
        print('Telegram token missing')
    print('Telegram webhook secret configured:',bool(os.getenv('TELEGRAM_WEBHOOK_SECRET')))
    keys=('WHATSAPP_TOKEN','WHATSAPP_PHONE_ID','META_GRAPH_VERSION','META_APP_SECRET','WHATSAPP_VERIFY_TOKEN')
    missing=[key for key in keys if not os.getenv(key)]
    if missing:
        print('WhatsApp missing:',', '.join(missing))
    else:
        try:
            version=os.environ['META_GRAPH_VERSION']
            phone=os.environ['WHATSAPP_PHONE_ID']
            response=httpx.get(f'https://graph.facebook.com/{version}/{phone}',
                headers={'Authorization':'Bearer '+os.environ['WHATSAPP_TOKEN']},timeout=10)
            print('WhatsApp phone accessible:', response.status_code==200 and response.json().get('id')==phone)
        except Exception as error:
            print('WhatsApp check failed:',type(error).__name__)
            return 1
    return 0


if __name__=='__main__':
    sys.exit(main())
