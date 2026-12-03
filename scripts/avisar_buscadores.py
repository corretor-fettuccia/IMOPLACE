#!/usr/bin/env python3
"""Avisa os buscadores depois de cada publicação no GitHub Pages.

1. Compara o sitemap.xml publicado agora com o da versão anterior (commit de origem do workflow)
   e separa as URLs novas, alteradas (lastmod diferente) e removidas.
2. IndexNow (Bing e outros buscadores; o Google não usa): envia essas URLs na hora.
   A chave fica em imoplace.json (indexNowChave) e o arquivo de verificação em site/{chave}.txt.
3. Google Search Console: se o sitemap mudou, reenvia o sitemap pela API oficial.
   Requer: API do Search Console ativada no projeto Google e a conta de serviço do GOOGLE_CREDENTIALS
   adicionada como proprietária da propriedade no Search Console.

Nunca derruba a publicação: qualquer falha vira aviso no log.
Uso: python scripts/avisar_buscadores.py [commit_anterior]
"""
import json
import os
import re
import subprocess
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from comum import RAIZ, aviso, config, log

INDEXNOW_API = 'https://api.indexnow.org/indexnow'
SEARCH_CONSOLE_API = 'https://www.googleapis.com/webmasters/v3/sites/{site}/sitemaps/{feed}'
RE_URL = re.compile(r'<url>\s*<loc>([^<]+)</loc>(?:\s*<lastmod>([^<]+)</lastmod>)?', re.S)


def ler_urls(xml: str) -> dict:
    """{url: lastmod} de um sitemap.xml."""
    return {loc.strip().replace('&amp;', '&'): (mod or '').strip() for loc, mod in RE_URL.findall(xml or '')}


def sitemap_anterior(commit: str) -> str:
    if not commit:
        return ''
    try:
        return subprocess.run(['git', 'show', f'{commit}:site/sitemap.xml'], cwd=RAIZ, capture_output=True,
                              text=True, check=True).stdout
    except (subprocess.CalledProcessError, OSError):
        return ''


def diferencas(antes: dict, depois: dict) -> list:
    """URLs novas ou com lastmod diferente, e URLs que saíram do sitemap (IndexNow aceita as removidas)."""
    mudou = [u for u, mod in depois.items() if antes.get(u) != mod]
    saiu = [u for u in antes if u not in depois]
    return sorted(set(mudou + saiu))


def indexnow(urls: list, conf: dict) -> bool:
    chave = str(conf.get('indexNowChave') or '').strip()
    if not urls:
        log('buscadores', 'IndexNow: nenhuma URL nova, alterada ou removida')
        return True
    if not re.fullmatch(r'[A-Za-z0-9-]{8,128}', chave):
        aviso('IndexNow: indexNowChave ausente ou inválida em imoplace.json; aviso não enviado')
        return False
    host = urlsplit(conf['urlPublica']).netloc
    corpo = {'host': host, 'key': chave, 'keyLocation': f'{conf["urlPublica"]}/{chave}.txt', 'urlList': urls[:10000]}
    req = Request(INDEXNOW_API, data=json.dumps(corpo).encode('utf-8'), method='POST',
                  headers={'Content-Type': 'application/json; charset=utf-8'})
    try:
        with urlopen(req, timeout=30) as r:
            log('buscadores', f'IndexNow: {len(corpo["urlList"])} URL(s) enviada(s) (HTTP {r.status})')
            return True
    except HTTPError as exc:
        aviso(f'IndexNow recusou o envio (HTTP {exc.code}). Confira se {corpo["keyLocation"]} está publicado.')
    except (URLError, OSError) as exc:
        aviso(f'IndexNow indisponível: {exc}')
    return False


def search_console(conf: dict) -> bool:
    token = os.environ.get('GOOGLE_ACCESS_TOKEN', '').strip()
    if not token:
        aviso('Search Console: GOOGLE_ACCESS_TOKEN ausente; sitemap não reenviado')
        return False
    feed = f'{conf["urlPublica"]}/sitemap.xml'
    preferida = str(conf.get('searchConsolePropriedade') or '').strip()
    host = urlsplit(conf['urlPublica']).netloc
    candidatas = [p for p in dict.fromkeys([preferida, f'sc-domain:{host}', f'{conf["urlPublica"]}/']) if p]
    ultimo = ''
    for prop in candidatas:
        url = SEARCH_CONSOLE_API.format(site=quote(prop, safe=''), feed=quote(feed, safe=''))
        req = Request(url, method='PUT', headers={'Authorization': 'Bearer ' + token, 'Content-Length': '0'})
        try:
            with urlopen(req, timeout=30):
                log('buscadores', f'Search Console: sitemap reenviado para {prop}')
                return True
        except HTTPError as exc:
            detalhe = exc.read(400).decode('utf-8', 'replace')
            ultimo = f'{prop}: HTTP {exc.code} {detalhe}'
            if exc.code not in (403, 404):
                break
        except (URLError, OSError) as exc:
            ultimo = f'{prop}: {exc}'
            break
    aviso('Search Console: sitemap não reenviado (' + ultimo + '). Ative a API do Search Console no projeto Google '
          'e adicione a conta de serviço como proprietária da propriedade.')
    return False


def main(commit: str = '') -> int:
    conf = config()
    if not conf['permitirIndexacao']:
        log('buscadores', 'Indexação desligada em imoplace.json; nada a avisar')
        return 0
    atual_arq = RAIZ / 'site' / 'sitemap.xml'
    if not atual_arq.is_file():
        log('buscadores', 'sitemap.xml ausente; nada a avisar')
        return 0
    atual = atual_arq.read_text(encoding='utf-8')
    antes_xml = sitemap_anterior(commit)
    urls = diferencas(ler_urls(antes_xml), ler_urls(atual))
    indexnow(urls, conf)
    if antes_xml.strip() != atual.strip():
        search_console(conf)
    else:
        log('buscadores', 'Search Console: sitemap igual ao anterior; não precisa reenviar')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else os.environ.get('COMMIT_ANTERIOR', '')))
    except Exception as exc:  # nunca derruba a publicação
        aviso(f'avisar_buscadores: {exc}')
        sys.exit(0)
