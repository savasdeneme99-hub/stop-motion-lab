import json, os, ssl, time, uuid
from pathlib import Path

import certifi
from urllib.request import Request, build_opener, HTTPRedirectHandler, HTTPSHandler, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit

API_BASE = 'https://api.ai33.pro'
PROVIDERS = ('elevenlabs', 'minimax', 'clone', 'edge', 'vbee', 'fishaudio')
TLS = ssl.create_default_context(cafile=certifi.where())
key = os.getenv('AI33_API_KEY', '').strip()

def configure(data_folder):
    global key
    credential_file = Path(data_folder) / '.ai33-key'
    if not key and credential_file.is_file():
        key = credential_file.read_text().strip()

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None
def api(path,body=None,headers=None):
    if not key:raise ValueError('Sunucuda AI33 bağlantısı yapılandırılmamış.')
    req=Request(API_BASE+path,body,{'xi-api-key':key,**(headers or {})})
    try:
        with build_opener(NoRedirect(), HTTPSHandler(context=TLS)).open(req,timeout=90) as response:return json.load(response)
    except HTTPError as e:
        if e.code in (401,403):
            raise ValueError('AI33 bağlantısı yetkilendirilemedi. Sunucudaki bağlantı ayarını kontrol edin.') from None
        raise ValueError(f'AI33 isteği tamamlanamadı (HTTP {e.code}).') from None
    except URLError as e:
        if isinstance(e.reason, ssl.SSLCertVerificationError):
            raise ValueError('AI33 sunucusunun sertifikası doğrulanamadı.') from None
        raise ValueError('AI33 hizmetine bağlanılamadı. Yeniden deneyin.') from None

def synth(folder,text,voice):
    out=folder/'ai33.mp3'
    if out.exists():return out
    task=folder/'ai33-task'
    if not task.exists():
        boundary=uuid.uuid4().hex
        parts=[f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k,v in [('text',text),('voice_id',voice)]]
        reply=api('/v3/text-to-speech',(''.join(parts)+f'--{boundary}--\r\n').encode(),{'Content-Type':'multipart/form-data; boundary='+boundary})
        tid=reply.get('task_id') or (reply.get('data') or {}).get('task_id')
        if not tid:raise ValueError('AI33 görev numarası döndürmedi.')
        tmp=task.with_suffix('.part');tmp.write_text(str(tid));tmp.replace(task)
    for attempt in range(300):
        data=api('/v1/task/'+quote(task.read_text(),safe=''))
        if data.get('status')=='error':
            task.unlink();raise ValueError('AI33 ses üretimini tamamlayamadı.')
        if data.get('status')=='done':
            link=(data.get('metadata') or {}).get('audio_url')
            if not link or urlsplit(link).scheme!='https':raise ValueError('AI33 ses bağlantısı eksik.')
            request = Request(link, headers={'User-Agent': 'StopMotionLab/1.0', 'Accept': 'audio/*'})
            tmp = out.with_suffix('.part')
            try:
                with urlopen(request, context=TLS, timeout=120) as resp:
                    if not resp.headers.get_content_type().startswith('audio/'):
                        raise ValueError('AI33 ses dosyası yerine farklı bir yanıt döndürdü.')
                    with tmp.open('wb') as file:
                        from shutil import copyfileobj
                        copyfileobj(resp, file)
            except HTTPError as error:
                raise ValueError(f'AI33 ses dosyası indirilemedi (HTTP {error.code}). Aynı görevi yeniden deneyebilirsin.') from None
            except URLError:
                raise ValueError('AI33 ses dosyası sunucusuna bağlanılamadı. Aynı görevi yeniden deneyebilirsin.') from None
            if not tmp.stat().st_size:raise ValueError('AI33 boş kayıt döndürdü.')
            tmp.replace(out);return out
        time.sleep(3)
    raise ValueError('AI33 üretimi sürüyor. Aynı göreve devam edebilirsin.')

def voices(query):
    from urllib.parse import urlencode
    provider = query.get('provider', 'elevenlabs')
    if provider not in PROVIDERS:
        raise ValueError('Ses kütüphanesi geçersiz.')
    params = {'provider': provider, 'page': max(1, int(query.get('page', 1))), 'page_size': 30}
    for name in ('search', 'language'):
        if query.get(name):
            params[name] = str(query[name])[:150]
    payload = api('/v3/voices?' + urlencode(params))
    rows = payload.get('data')
    if not isinstance(rows, list):
        raise ValueError('AI33 ses listesi okunamadı.')
    voices = []
    for row in rows:
        voice_id = row.get('voice_id')
        name = row.get('name')
        if not voice_id or not name:
            continue
        preview = row.get('preview_url') or ''
        language = query.get('language')
        for variant in row.get('languages') or []:
            if variant.get('language') == language and variant.get('preview_url'):
                preview = variant['preview_url']
                break
        prefixes = tuple(p + sep for p in PROVIDERS for sep in ('_', ':'))
        if not voice_id.startswith(prefixes):
            voice_id = provider + '_' + voice_id
        voices.append({'id': voice_id, 'name': name, 'accent': row.get('accent') or '',
                       'description': row.get('description') or '',
                       'preview': preview if urlsplit(preview).scheme == 'https' else ''})
    return {'voices': voices, 'more': bool((payload.get('pagination') or {}).get('has_more'))}
