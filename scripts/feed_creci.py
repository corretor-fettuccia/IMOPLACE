"""5.6.0: feed-creci-org.xml — Portal CRECI (portalcreci.org.br), padrão "Portal CRECI" (raiz <publish>).

Documentação: https://ajuda.portalcreci.org.br (Documentação integração XML).
Entra o imóvel marcado para o marketplace (PUBLICAR_META), disponível, com preço, foto, bairro e CEP.
O portal lê a URL uma vez por dia; imóvel que sai do feed sai do portal. A URL não pode mudar.
"""
import json
import os
import re
import unicodedata
import urllib.parse
import urllib.request

import paginas
from comum import aviso, gravar, gravar_json, ler_json, log

ARQUIVO = 'feed-creci-org.xml'
CACHE = 'creci-cep.json'        # CEPs já consultados, para não consultar de novo
MAX_CONSULTAS = 25              # por publicação
# Tabelas oficiais do portal: tipo do cadastro -> (master_type, type)
TIPOS = {'apartamento': ('M-1', 'M-1-T-1'), 'cobertura': ('M-1', 'M-1-T-3'), 'casa': ('M-2', 'M-2-T-1'),
         'sobrado': ('M-2', 'M-2-T-2'), 'terreno': ('M-4', 'M-4-T-1')}
# "Comercial" não diz qual: o subtipo vem da primeira palavra encontrada no título.
COMERCIAIS = (('pavilhao', 'M-3-T-6'), ('galpao', 'M-3-T-6'), ('predio', 'M-3-T-11'), ('conjunto', 'M-3-T-2'),
              ('consultorio', 'M-3-T-3'), ('restaurante', 'M-3-T-13'), ('hotel', 'M-3-T-7'), ('sobreloja', 'M-3-T-18'),
              ('loja', 'M-3-T-16'), ('salao', 'M-3-T-16'), ('sala', 'M-3-T-15'))
# Cidades com CEP único, e ruas já conferidas (chave como em _chave).
CEP_CIDADE = {'rs|nova santa rita': '92480000'}
CEP_RUAS = {'rs|porto alegre|rua carlos huber': '91330150', 'rs|canoas|rua vinte e quatro de outubro': '92200770',
            'rs|canoas|avenida do nazario': '92035000', 'rs|gramado|rua nestor lain': '95678104'}
RE_RUA = re.compile(r'\b(rua|r\.|avenida|av\.|av|estrada|rodovia|travessa|alameda|pra[çc]a|largo)\s+([^,;/\-–|\d]+)(?:\s*,?\s*(?:n[ºo°.]*\s*)?(\d+))?', re.I)
TIPOS_RUA = {'r.': 'Rua', 'av': 'Avenida', 'av.': 'Avenida', 'praca': 'Praça'}
RE_YOUTUBE = re.compile(r'(?:youtube(?:-nocookie)?\.com/(?:watch\?(?:.*&)?v=|embed/|shorts/)|youtu\.be/)([\w-]{11})')


def _norm(v):
    s = ''.join(c for c in unicodedata.normalize('NFD', str(v or '')) if not unicodedata.combining(c))
    return ' '.join(s.lower().split())


def _texto(v):
    """Texto em CDATA, sem espaços nas pontas nem caracteres proibidos em XML."""
    s = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', str(v or '')).strip().replace(']]>', ']] >')
    return f'<![CDATA[{s}]]>'


def _valor(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _tag(nome, v):
    return '' if v is None or v == '' else f'<{nome}>{v}</{nome}>'


def _esc(v):
    from xml.sax.saxutils import escape
    return escape(str(v or '').strip())


def creci_formatado(v):
    """'83599F', '83.599-F' -> '83599-F' (formato 9999999-F do portal). Vazio se inválido."""
    m = re.fullmatch(r'(?:CRECI)?(?:RS)?(\d{1,7})([FJ])', re.sub(r'[^0-9A-Z]', '', str(v or '').upper()))
    return f'{int(m[1])}-{m[2]}' if m else ''


def tipo_creci(e):
    tipo = _norm(e.get('tipo'))
    if tipo == 'comercial':
        titulo = _norm(e.get('titulo'))
        achados = [(m.start(), sub) for p, sub in COMERCIAIS for m in [re.search(rf'\b{p}\b', titulo)] if m]
        return ('M-3', min(achados)[1]) if achados else ('M-3', 'M-3-T-15')
    return TIPOS.get(tipo)


def rua(endereco):
    """(tipo, nome, número) do endereço público, ou None quando só há bairro/cidade."""
    m = RE_RUA.search(str(endereco or ''))
    if not m or len(m[2].strip()) < 3:
        return None
    t = m[1].lower()
    return TIPOS_RUA.get(_norm(t), t.capitalize()), m[2].strip(), m[3] or ''


class Ceps:
    """CEP do imóvel: cadastro; CEP escrito no endereço; rua (já conferida, guardada ou ViaCEP); cidade de CEP único."""

    def __init__(self, site):
        self.arq, self.cache, self.feitas, self.mudou = site / CACHE, ler_json(site / CACHE, {}) or {}, 0, False

    def do_imovel(self, e):
        loc = e.get('localizacao') or {}
        for texto in (re.sub(r'\D', '', str(loc.get('cep') or '')), str(loc.get('endereco') or '')):
            m = re.search(r'(?<!\d)(\d{5})-?(\d{3})(?!\d)', texto)
            if m and m[1] + m[2] != '00000000':
                return m[1] + m[2]
        cidade = f'{_norm(loc.get("uf"))}|{_norm(loc.get("cidade"))}'
        if cidade in CEP_CIDADE:
            return CEP_CIDADE[cidade]
        r = rua(loc.get('endereco'))
        return self._da_rua(cidade, loc, f'{r[0]} {r[1]}') if r else None

    def _da_rua(self, cidade, loc, nome):
        chave = f'{cidade}|{_norm(nome)}'
        if chave in CEP_RUAS:
            return CEP_RUAS[chave]
        chave += f'|{_norm(loc.get("bairro"))}'
        if chave in self.cache:
            return self.cache[chave]
        if self.feitas >= MAX_CONSULTAS or os.environ.get('IMOPLACE_GEOCODIFICAR') != '1':   # só na publicação
            return None
        self.feitas += 1
        url = 'https://viacep.com.br/ws/' + '/'.join(urllib.parse.quote(str(x).strip(), safe='') for x in (loc['uf'], loc['cidade'], nome)) + '/json/'
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Imoplace/5.6 (+https://imoplace.com.br)'})
            with urllib.request.urlopen(req, timeout=10) as resp:
                dados = json.loads(resp.read().decode('utf-8'))
        except Exception as exc:   # serviço fora: tenta de novo na próxima publicação
            log('feeds', f'CRECI: consulta de CEP falhou ({type(exc).__name__}); tento na próxima publicação')
            return None
        iguais = [d for d in dados if isinstance(d, dict) and _norm(d.get('logradouro')) == _norm(nome)] if isinstance(dados, list) else []
        no_bairro = [d for d in iguais if _norm(d.get('bairro')) == _norm(loc.get('bairro'))]
        ceps = [re.sub(r'\D', '', str(d.get('cep') or '')) for d in no_bairro or iguais]
        # Rua com vários CEPs fora do bairro do cadastro: não dá para saber qual; melhor pedir o CEP.
        cep = ceps[0] if ceps and len(ceps[0]) == 8 and (no_bairro or len(set(ceps)) == 1) else None
        self.cache[chave] = cep
        self.mudou = True
        return cep

    def salvar(self):
        if self.mudou:
            gravar_json(self.arq, dict(sorted(self.cache.items())))


def _property(e, cep, fotos, coordenadas):
    loc = e.get('localizacao') or {}
    mestre, sub = tipo_creci(e)
    r = rua(loc.get('endereco'))
    lat, lng, origem = coordenadas
    mapa = origem in ('cadastro', 'endereco')   # ponto aproximado (bairro/cidade) não vai para o mapa
    dinheiro = lambda v: f'{v:.2f}' if _valor(v) and v > 0 else None
    obs = e['titulo'] + '\n\n' + paginas.descricao_simples(e.get('descricao'))
    comum = (_tag('total_area', dinheiro(e.get('areaTotal'))) + _tag('useful_area', dinheiro(e.get('areaUtil')))
             + _tag('financing', 1 if e.get('financiamento') else 0) + _tag('obs', _texto(obs))
             + _tag('reference_code', _esc(e['id'])) + _tag('master_type', mestre) + _tag('type', sub)
             + '<purpose><season_available>0</season_available><rent_available>0</rent_available>'
             + _tag('sell_price', dinheiro(e['preco'])) + '<sell_available>1</sell_available>'
             + _tag('condominium_value', dinheiro(e.get('condominio'))) + _tag('iptu_value', dinheiro(e.get('iptuAnual'))) + '</purpose>'
             + '<address>' + _tag('show_map', 1 if mapa else 0)
             + (_tag('latitude', lat) + _tag('longitude', lng) if mapa else '')
             + _tag('show_address', (2 if r[2] else 1) if r else 0)
             + (_tag('type_address', _esc(r[0])) + _tag('street_address', _esc(r[1])) + _tag('number', r[2]) if r else '')
             + _tag('neighborhood', _texto(loc.get('bairro'))) + _tag('city', _texto(loc.get('cidade')))
             + _tag('state', _esc(loc.get('uf'))) + _tag('zipcode', cep) + '</address>')
    comp = '' if paginas.sem_comodos(e) else ''.join(
        _tag(n, int(e[c]) if _valor(e.get(c)) else None)
        for n, c in (('vagancy', 'vagas'), ('bathroom', 'banheiros'), ('suite', 'suites'), ('bedroom', 'dormitorios')))
    imagens = ''.join(f'<photo><order>{n}</order><big_file_url>{_texto(u)}</big_file_url><small_file_url>{_texto(u)}</small_file_url>'
                      f'<label>{_esc(leg) or f"Foto {n}"}</label></photo>' for n, (u, leg) in enumerate(fotos, 1))
    videos = list(dict.fromkeys(m[1] for x in e.get('midias') or [] if x.get('visivel', True)
                                for m in [RE_YOUTUBE.search(str(x.get('url') or ''))] if m))
    yt = ''.join(f'<youtubelink><order>{n}</order><url>https://www.youtube.com/watch?v={v}</url></youtubelink>' for n, v in enumerate(videos, 1))
    return (f'<property><common_data>{comum}</common_data>' + _tag('composition', comp)
            + f'<photos>{imagens}</photos>' + _tag('youtubelinks', yt) + '</property>')


def gravar_feed_creci(entradas, site, conf):
    import gerador   # fotos em JPG e coordenadas: as mesmas do feed da Meta
    creci = next((c for c in (creci_formatado((e.get('anunciante') or {}).get('creci')) for e in entradas) if c), '')
    if not creci:
        aviso(f'CRECI: nenhum imóvel com CRECI válido no cadastro; {ARQUIVO} mantido como está')
        return
    ceps, corpo = Ceps(site), []
    for e in entradas:
        feeds, loc = e.get('feeds') or {}, e.get('localizacao') or {}
        if not feeds.get('meta') or (feeds.get('disponibilidade') or 'in_stock') != 'in_stock':
            continue   # vendido ou indisponível sai do portal
        cep = ceps.do_imovel(e)
        faltas = [n for n, ok in (('preço', _valor(e.get('preco')) and e['preco'] > 0), ('foto', bool(e.get('imagens'))),
                                  ('tipo reconhecido', bool(tipo_creci(e))), ('bairro', bool(loc.get('bairro'))),
                                  ('cidade', bool(loc.get('cidade'))), ('UF', bool(loc.get('uf'))),
                                  ('CEP (preencha a rua ou o CEP no endereço)', bool(cep))) if not ok]
        fotos = []
        if not faltas:
            fotos = [(u, f.get('legenda')) for f in e['imagens'][:gerador.META_FOTOS]
                     for u in [gerador._foto_meta(f, site, conf['urlPublica'], set())] if u]
            if not fotos:
                faltas = ['foto em JPG']
        if faltas:
            aviso(f'CRECI: imóvel {e["id"]} marcado, mas fora do feed — falta {", ".join(faltas)} no cadastro')
            continue
        corpo.append(_property(e, cep, fotos, gerador.coordenadas_meta(e, site)))
    ceps.salvar()
    gravar(site / ARQUIVO, '<?xml version="1.0" encoding="UTF-8"?>\n<publish xmlns="http://tempuri.org/XMLSchema1.xsd">\n'
           f'<client_info><creci>{creci}</creci></client_info>\n<properties>\n' + '\n'.join(corpo) + '\n</properties>\n</publish>\n')
    log('feeds', f'{ARQUIVO}: {len(corpo)} imóvel(is) no padrão Portal CRECI')
