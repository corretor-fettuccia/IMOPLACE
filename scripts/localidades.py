"""ImoPlace 5.1.0 — páginas de cidade e de bairro (/cidades/<cidade>/ e /cidades/<cidade>/<bairro>/).

Regras:
- Cidades e bairros vêm do cadastro do CORE (abas CIDADES e BAIRROS). Valor digitado fora do cadastro não gera página.
- O imóvel entra pela cidade/UF e pelo bairro, comparados sem acento e sem diferença de maiúsculas.
- Vendido não entra na listagem nem na contagem.
- Página existe a partir de 1 imóvel disponível. Vai ao Google (index + sitemap) só com MINIMO_INDEXAR imóveis
  e texto de apresentação preenchido; antes disso fica noindex,follow.
- Bairro com "gerar página" = NÃO não tem página.
- A pasta site/cidades/ é inteira deste módulo: o que não é página esperada é removido. Nada fora dela é tocado.
- O endereço (slug) vem do cadastro e não muda quando o nome muda.
"""
import json
import re
import shutil
import unicodedata
from datetime import datetime, timezone

import paginas
from comum import dentro, gravar, gravar_json, log

PASTA = 'cidades'
INDICE = 'cidades/indice.json'
MINIMO_INDEXAR = 3
RE_SLUG = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')

PLURAIS = {'apartamento': 'apartamentos', 'casa': 'casas', 'sobrado': 'sobrados', 'cobertura': 'coberturas',
           'studio': 'studios', 'terreno': 'terrenos', 'comercial': 'imóveis comerciais'}


def chave(v):
    """Comparação tolerante: sem acento, minúsculas, espaços únicos."""
    s = unicodedata.normalize('NFD', str(v or '')).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'\s+', ' ', re.sub(r"[^a-z0-9 ]+", ' ', s.lower())).strip()


def slug(v):
    return re.sub(r'-+', '-', chave(v).replace(' ', '-')).strip('-')[:80]


def _slug_ok(v, nome):
    v = str(v or '').strip().lower()
    return v if RE_SLUG.match(v) else slug(nome)


def normalizar(locais):
    """Cadastro vindo do feed → {'cidades': {id: {...}}, 'bairros': {id: {...}}}; entradas inválidas são ignoradas."""
    locais = locais if isinstance(locais, dict) else {}
    cidades, bairros, usados_c = {}, {}, set()
    for c in locais.get('cidades') or []:
        if not isinstance(c, dict):
            continue
        cid, nome = str(c.get('id') or '').strip(), str(c.get('nome') or '').strip()[:80]
        if not cid or not nome:
            continue
        s = _slug_ok(c.get('slug'), nome)
        if not s or s in usados_c:
            continue
        usados_c.add(s)
        cidades[cid] = {'id': cid, 'nome': nome, 'uf': str(c.get('uf') or '').strip().upper()[:2], 'slug': s,
                        'texto': str(c.get('texto') or '').strip()[:6000], 'atualizadoEm': str(c.get('atualizadoEm') or '')[:40]}
    usados_b = set()
    for b in locais.get('bairros') or []:
        if not isinstance(b, dict):
            continue
        bid, nome, cid = str(b.get('id') or '').strip(), str(b.get('nome') or '').strip()[:80], str(b.get('cidadeId') or '').strip()
        if not bid or not nome or cid not in cidades:
            continue
        s = _slug_ok(b.get('slug'), nome)
        if not s or (cid, s) in usados_b:
            continue
        usados_b.add((cid, s))
        bairros[bid] = {'id': bid, 'cidadeId': cid, 'nome': nome, 'slug': s, 'texto': str(b.get('texto') or '').strip()[:6000],
                        'gerarPagina': b.get('gerarPagina') is not False, 'atualizadoEm': str(b.get('atualizadoEm') or '')[:40]}
    return {'cidades': cidades, 'bairros': bairros}


def localizar(entrada, cad):
    """(cidade, bairro) do cadastro para o imóvel; None onde não houver correspondência."""
    loc = entrada.get('localizacao') or {}
    kc, uf = chave(loc.get('cidade')), str(loc.get('uf') or '').strip().upper()
    if not kc:
        return None, None
    candidatas = [c for c in cad['cidades'].values() if chave(c['nome']) == kc]
    cidade = next((c for c in candidatas if c['uf'] == uf), None) or (candidatas[0] if len(candidatas) == 1 and not uf else None)
    if not cidade:
        return None, None
    kb = chave(loc.get('bairro'))
    bairro = next((b for b in cad['bairros'].values() if b['cidadeId'] == cidade['id'] and chave(b['nome']) == kb), None) if kb else None
    return cidade, bairro


def _disponivel(e):
    return paginas.disponibilidade(e) != 'sold'


def _lastmod(*valores):
    datas = []
    for v in valores:
        try:
            d = datetime.fromisoformat(str(v or '').replace('Z', '+00:00'))
        except ValueError:
            continue
        datas.append(d if d.tzinfo else d.replace(tzinfo=timezone.utc))
    return max(datas).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S+00:00') if datas else ''


def planejar(entradas, locais):
    """Decide quais páginas existem. Devolve (paginas, links) — links[codigo] = {'cidade': {...}, 'bairro': {...}}."""
    cad = normalizar(locais)
    por_cidade, por_bairro = {}, {}
    vinculo = {}
    for e in entradas:
        cidade, bairro = localizar(e, cad)
        if not cidade:
            continue
        vinculo[e['codigo']] = (cidade, bairro)
        if not _disponivel(e):
            continue
        por_cidade.setdefault(cidade['id'], []).append(e)
        if bairro and bairro['gerarPagina']:
            por_bairro.setdefault(bairro['id'], []).append(e)
    paginas_ = {}
    for cid, lista in por_cidade.items():
        c = cad['cidades'][cid]
        caminho = f'{PASTA}/{c["slug"]}/'
        paginas_[caminho] = {'tipo': 'cidade', 'cidade': c, 'bairro': None, 'imoveis': lista, 'caminho': caminho,
                             'indexar': len(lista) >= MINIMO_INDEXAR and bool(c['texto'])}
    for bid, lista in por_bairro.items():
        b = cad['bairros'][bid]
        c = cad['cidades'][b['cidadeId']]
        if f'{PASTA}/{c["slug"]}/' not in paginas_:
            continue
        caminho = f'{PASTA}/{c["slug"]}/{b["slug"]}/'
        paginas_[caminho] = {'tipo': 'bairro', 'cidade': c, 'bairro': b, 'imoveis': lista, 'caminho': caminho,
                             'indexar': len(lista) >= MINIMO_INDEXAR and bool(b['texto'])}
    links = {}
    for cod, (c, b) in vinculo.items():
        lk = {}
        pc = f'{PASTA}/{c["slug"]}/'
        if pc in paginas_:
            lk['cidade'] = {'nome': c['nome'], 'uf': c['uf'], 'caminho': pc}
            if b and f'{pc}{b["slug"]}/' in paginas_:
                lk['bairro'] = {'nome': b['nome'], 'caminho': f'{pc}{b["slug"]}/'}
        if lk:
            links[cod] = lk
    return paginas_, links


# ---------- HTML ----------
h = paginas.h


def _ativo(rel):
    return '/' + paginas.ativo(rel)[len(paginas.RAIZ_REL):]


FAV_SVG = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-7-4.6-9.3-9.2C1.3 8.6 3.2 5 6.6 5c2 0 3.6 1.1 5.4 3 '
           '1.8-1.9 3.4-3 5.4-3 3.4 0 5.3 3.6 3.9 6.8C19 16.4 12 21 12 21z"/></svg>')


def _card(e):
    """Card igual ao da home (5.4.1): até 5 fotos no carrossel (2ª a 5ª só carregam no hover), pontos e favorito."""
    fotos = (e.get('imagens') or [])[:5]
    if fotos:
        pics = [paginas.picture(f, e, 'eager' if k == 0 else 1, CARD_SIZES).replace(paginas.RAIZ_REL + 'imoveis/', '/imoveis/')
                for k, f in enumerate(fotos)]   # 5.4.2: capa do card carrega na hora
    else:
        pics = [f'<img src="/assets/img/sem-imagem.svg" alt="{h(e["titulo"])}" loading="lazy" width="640" height="400">']
    slides = ''.join(f'<div class="sl{" on" if k == 0 else ""}">{p if k == 0 else f"<template>{p}</template>"}</div>'
                     for k, p in enumerate(pics))
    pontos = ''.join('<i class="on"></i>' if k == 0 else '<i></i>' for k in range(len(pics)))
    fav = (f'<button class="fav" type="button" aria-pressed="false" aria-label="Salvar {h(e["titulo"])}" '
           f'title="Favorito neste navegador">{FAV_SVG}</button>')
    s = paginas.selo(e)
    tarja = f'<span class="tarja tarja--{h(s[0])}">{h(s[1])}</span>' if s else ''
    tag = f'<span class="tag">{h(e["tag"])}</span>' if e.get('tag') else ''
    preco = paginas.preco_html(e)
    def v(x):
        if isinstance(x, float) and x.is_integer():
            x = int(x)
        return h(str(x).replace('.', ',')) if isinstance(x, float) else h(x)
    specs = especs(e, v)
    return (f'<article class="card {paginas.estado_classe(e)}" data-codigo="{h(e["codigo"])}"><div class="thumb">{tag}{tarja}'
            f'{fav}{slides}<span class="plb"></span><div class="dots" aria-hidden="true">{pontos}</div></div>'
            f'<div class="body"><div class="price">{preco}</div>'
            f'<a class="title" href="/imoveis/{h(e["codigo"])}/">{h(e.get("tipo"))} · {h(e["titulo"])}</a>'
            f'<div class="where">{h(paginas.local(e))}</div>'
            + (f'<div class="specs">{specs}</div>' if specs else '') + '</div></article>')


CARD_SIZES = '(max-width: 820px) 50vw, (max-width: 1100px) 33vw, 330px'   # 5.4.0: tamanho real do card


def area_card(e):
    """Área do card: útil ou, sem ela, total (5.4.0). None quando nenhuma foi cadastrada."""
    for k in ('areaUtil', 'areaTotal'):
        x = e.get(k)
        if isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0:
            return x
    return None


def especs(e, v):
    """Specs do card; terreno mostra só a área (5.3.0). 5.4.0: campo vazio some (sem "—"); zero digitado aparece."""
    partes = []
    if not paginas.sem_comodos(e):
        for k, r in (('dormitorios', 'dorm.'), ('banheiros', 'banh.'), ('vagas', 'vagas')):
            if e.get(k) is not None and e.get(k) != '':
                partes.append(f'<span><b>{v(e.get(k))}</b> {r}</span>')
    area = area_card(e)
    if area:
        partes.append(f'<span><b>{v(area)}</b> m²</span>')
    return ''.join(partes)


def _tipos(lista):
    cont = {}
    for e in lista:
        t = str(e.get('tipo') or '').strip().lower()
        if t:
            cont[t] = cont.get(t, 0) + 1
    return [PLURAIS.get(t, t + 's') for t, _ in sorted(cont.items(), key=lambda x: (-x[1], x[0]))]


def _faixa_preco(lista):
    precos = [e['preco'] for e in lista if isinstance(e.get('preco'), (int, float)) and not isinstance(e.get('preco'), bool) and e['preco'] > 0]
    if not precos:
        return ''
    a, b = min(precos), max(precos)
    return f'a partir de {paginas.brl(a)}' if a == b else f'de {paginas.brl(a)} a {paginas.brl(b)}'


def _juntar(itens):
    return itens[0] if len(itens) == 1 else ', '.join(itens[:-1]) + ' e ' + itens[-1]


def _nome_lugar(p):
    c = p['cidade']
    uf = f' – {c["uf"]}' if c['uf'] else ''
    return (f'{p["bairro"]["nome"]}, {c["nome"]}' if p['bairro'] else c['nome']) + uf


def _descricao(p):
    n = len(p['imoveis'])
    lugar = f'no {p["bairro"]["nome"]}, {p["cidade"]["nome"]}' if p['bairro'] else f'em {p["cidade"]["nome"]}'
    frase = f'{n} {"imóvel" if n == 1 else "imóveis"} à venda {lugar}'
    tipos = _tipos(p['imoveis'])[:3]
    if tipos:
        frase += ': ' + _juntar(tipos)
    faixa = _faixa_preco(p['imoveis'])
    if faixa:
        frase += ', ' + faixa
    return (frase + '. Fotos, valores e contato direto no Imoplace.')[:160]


def _ordenar(lista):
    return sorted(lista, key=lambda e: (-int(bool(e.get('destaque'))), paginas.disponibilidade(e) != 'in_stock', e.get('ordem') or 0, -int(e['id'])))


def html(p, todas, conf):
    base = conf['urlPublica']
    url = f'{base}/{p["caminho"]}'
    c, b = p['cidade'], p['bairro']
    n = len(p['imoveis'])
    lugar = _nome_lugar(p)
    h1 = f'Imóveis à venda em {b["nome"]}, {c["nome"]}' if b else f'Imóveis à venda em {c["nome"]}'
    titulo = f'{n} {"imóvel" if n == 1 else "imóveis"} à venda em {lugar} | {conf.get("nome") or "Imoplace"}'
    descricao = _descricao(p)
    robots = paginas.ROBOTS_INDEX if (conf['permitirIndexacao'] and p['indexar']) else 'noindex,follow'
    lista = _ordenar(p['imoveis'])
    texto = paginas.descricao_html((b or c)['texto']) if (b or c)['texto'] else ''
    trilha_vis = [('Início', '/'), (c['nome'], f'/{PASTA}/{c["slug"]}/')] + ([(b['nome'], f'/{p["caminho"]}')] if b else [])

    itens_trilha = []
    for k, (t, u) in enumerate(trilha_vis):
        atual = ' aria-current="page"' if k == len(trilha_vis) - 1 else ''
        itens_trilha.append(f'<li><a href="{h(u)}"{atual}>{h(t)}</a></li>')
    nav = '<nav class="loc-trilha" aria-label="Você está em"><ol>' + ''.join(itens_trilha) + '</ol></nav>'
    # Bairros da cidade (na cidade: todos; no bairro: os outros).
    irmaos = sorted([x for x in todas.values() if x['tipo'] == 'bairro' and x['cidade']['id'] == c['id'] and x is not p],
                    key=lambda x: (-len(x['imoveis']), chave(x['bairro']['nome'])))
    bairros_html = ''
    if irmaos:
        rot = 'Bairros' if not b else f'Outros bairros de {c["nome"]}'
        bairros_html = (f'<section class="loc-bairros" aria-label="{h(rot)}"><h2>{h(rot)}</h2><ul>' + ''.join(
            f'<li><a href="/{h(x["caminho"])}">{h(x["bairro"]["nome"])} <span>{len(x["imoveis"])}</span></a></li>' for x in irmaos) + '</ul></section>')
    voltar = f'<p class="loc-voltar"><a href="/{PASTA}/{h(c["slug"])}/">Ver todos os imóveis em {h(c["nome"])} →</a></p>' if b else ''
    cards = ''.join(_card(e) for e in lista)
    ld = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': url + '#pagina', 'url': url, 'name': h1, 'description': descricao, 'inLanguage': 'pt-BR',
         'dateModified': _lastmod(*[e.get('atualizadoEm') for e in lista], (b or c)['atualizadoEm']) or None,
         'about': {'@type': 'Place', 'name': lugar},
         'mainEntity': {'@type': 'ItemList', 'numberOfItems': n, 'itemListElement': [
             {'@type': 'ListItem', 'position': k + 1, 'url': f'{base}/imoveis/{e["codigo"]}/', 'name': e['titulo']} for k, e in enumerate(lista)]}},
        {'@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': k + 1, 'name': t, 'item': base + u} for k, (t, u) in enumerate(trilha_vis)]}]}
    ld['@graph'][0] = {k: v for k, v in ld['@graph'][0].items() if v is not None}
    ldj = json.dumps(ld, ensure_ascii=False).replace('<', '\\u003c')
    return f'''<!doctype html>
<html lang="pt-BR" data-root="/">
<head>
<meta charset="utf-8">
<link rel="icon" href="/favicon.ico" sizes="48x48"><link rel="icon" type="image/png" sizes="96x96" href="/favicon-96x96.png"><link rel="apple-touch-icon" href="/apple-touch-icon.png">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{h(titulo)}</title>
<meta name="description" content="{h(descricao)}">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{h(url)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{h(url)}">
<meta property="og:title" content="{h(titulo)}">
<meta property="og:description" content="{h(descricao)}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:wght@500;700;800&family=Public+Sans:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{_ativo("assets/css/style.css")}">
<link rel="stylesheet" href="{_ativo("assets/css/localidades.css")}">
<script type="application/ld+json">{ldj}</script>
</head>
<body>
<header class="bar"><div class="wrap">
<a href="/" class="logo" aria-label="Imoplace, página inicial"><img src="/assets/img/logo.png" alt="" width="50" height="44"><span>Imoplace</span></a>
<nav aria-label="Principal"><a href="/noticias/">Notícias</a><a href="/#imoveis">Comprar</a><a href="/?categoria=lancamento#imoveis">Lançamentos</a></nav>
<div class="actions"><a class="btn btn-accent" href="/anunciar/">Anuncie seu imóvel</a></div>
</div></header>
<main class="wrap loc-pagina" id="localidade" data-local="{h(p["caminho"])}">
{nav}
<div class="list-head"><div><h1 class="loc-h1">{h(h1)}</h1><span>{n} {"imóvel disponível" if n == 1 else "imóveis disponíveis"}</span></div></div>
{f'<div class="loc-texto">{texto}</div>' if texto else ''}
<div class="grid loc-grid">{cards}</div>
{voltar}
{bairros_html}
</main>
<footer><div class="wrap"><span>© {h(conf.get('ano', '2026'))} Imoplace · imoplace.com.br · Corretor credenciado CRECI 83599F</span><span>Informações sujeitas a confirmação com o anunciante.</span></div></footer>
<script src="{_ativo("assets/js/protecao.js")}"></script>
<script src="{_ativo("assets/js/main.js")}"></script>
<script>bindCards(document.querySelector('.loc-grid'));</script>
</body></html>
'''


def gerar(entradas, locais, site, conf):
    """Grava as páginas, limpa o que sobrou em site/cidades/ e o índice usado pelo sitemap.
    Devolve links[codigo] para o anúncio apontar para a sua cidade e o seu bairro."""
    if locais is None:
        # Feed sem cadastro (planilha anterior à 5.1.0): as páginas que já existem ficam como estão.
        log('localidades', 'sem cadastro de cidades e bairros no feed; páginas de localidade não alteradas')
        return _links_do_indice(site)
    pags, links = planejar(entradas, locais)
    raiz = site / PASTA
    esperadas = set()
    for caminho, p in pags.items():
        destino = site / caminho / 'index.html'
        if not dentro(site, destino):
            continue
        gravar(destino, html(p, pags, conf))
        esperadas.add(destino.resolve())
    _limpar(raiz, esperadas, site)
    indice = {'geradoEm': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'minimoIndexar': MINIMO_INDEXAR,
              'paginas': [{'caminho': c, 'tipo': p['tipo'], 'imoveis': len(p['imoveis']), 'indexar': p['indexar'],
                           'lastmod': _lastmod(*[e.get('atualizadoEm') for e in p['imoveis']], (p['bairro'] or p['cidade'])['atualizadoEm'])}
                          for c, p in sorted(pags.items())],
              'links': links}
    anterior = _ler_indice(site) or {}
    if {k: v for k, v in anterior.items() if k != 'geradoEm'} == {k: v for k, v in indice.items() if k != 'geradoEm'}:
        indice['geradoEm'] = anterior.get('geradoEm', indice['geradoEm'])
    gravar_json(site / INDICE, indice)
    n_idx = sum(1 for p in pags.values() if p['indexar'])
    log('localidades', f'{len(pags)} página(s) de cidade/bairro ({n_idx} no Google); {len(links)} anúncio(s) com link para a localidade')
    return links


def _links_do_indice(site):
    return (_ler_indice(site) or {}).get('links') or {}


def _ler_indice(site):
    try:
        return json.loads((site / INDICE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _limpar(raiz, esperadas, site):
    if not raiz.is_dir() or not dentro(site, raiz):
        return
    for arq in sorted(raiz.rglob('index.html'), key=lambda p: -len(p.parts)):
        if arq.resolve() not in esperadas:
            arq.unlink()
            log('localidades', f'removida: {arq.parent.relative_to(site).as_posix()}/')
    for pasta in sorted((p for p in raiz.rglob('*') if p.is_dir()), key=lambda p: -len(p.parts)):
        if not any(pasta.iterdir()):
            pasta.rmdir()
    for extra in raiz.rglob('*'):
        if extra.is_file() and extra.name not in ('index.html', 'indice.json'):
            extra.unlink()


def paginas_sitemap(site, base):
    """(url, lastmod) das páginas que vão ao Google."""
    return [(f'{base}/{p["caminho"]}', p.get('lastmod') or '') for p in ((_ler_indice(site) or {}).get('paginas') or [])
            if p.get('indexar') and (site / p['caminho'] / 'index.html').is_file()]


def paginas_existentes(site):
    return {p['caminho'] for p in ((_ler_indice(site) or {}).get('paginas') or []) if (site / p['caminho'] / 'index.html').is_file()}
