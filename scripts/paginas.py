"""ImoPlace — HTML das páginas dos imóveis (layout do ImoPlace v2.1, sem dados de demonstração)."""
from midias import colecao, alvo, estilo, pixels, ALLOW, SANDBOX
from formatos_imagens import ordem_formatos
import hashlib
import html
import json
import re
from pathlib import Path
from urllib.parse import quote

RAIZ_REL = '../../'
SITE = Path(__file__).resolve().parent.parent / 'site'


def ativo(rel):
    """Endereço do arquivo com a versão (hash do conteúdo): cada publicação força o navegador e a CDN a baixar o novo."""
    try: v = hashlib.sha256((SITE / rel).read_bytes()).hexdigest()[:10]
    except OSError: return RAIZ_REL + rel
    return f'{RAIZ_REL}{rel}?v={v}'
# Permite ao Google exibir fotos grandes nos resultados e no Discover.
ROBOTS_INDEX = 'index,follow,max-image-preview:large'

# Tipo do imóvel no painel → tipo schema.org. Terreno não é moradia, então fica como Place.
TIPOS_SCHEMA = {'casa': 'SingleFamilyResidence', 'sobrado': 'SingleFamilyResidence',
                'apartamento': 'Apartment', 'terreno': 'Place'}


def h(v):
    return html.escape(str(v if v is not None else ''), quote=True)


# Descrição do imóvel: mesma formatação parcial das notícias.
#   "## Título" → subtítulo · "- item" → lista · linha em branco → novo parágrafo · **negrito**
# Texto antigo sem marcação continua igual: cada linha vira quebra de linha no mesmo parágrafo.
INVISIVEIS = '\u3164\u2800\u200b\u200c\u200d\u2060\ufeff\u00a0'


def _linha_vazia(raw: str) -> bool:
    return not raw.strip().strip(INVISIVEIS).strip()


RE_SUBTITULO = re.compile(r'^#{2,3}\s*(.*?)\s*#*$')


def subtitulo(linha):
    """5.4.0: '## Texto', '##Texto' e '##Texto##' viram subtítulo (antes só com espaço depois de ##)."""
    if not linha.startswith('##'):
        return None
    m = RE_SUBTITULO.match(linha)
    return m.group(1) if m and m.group(1) else None


def descricao_html(texto: str) -> str:
    out, paragrafo, lista = [], [], False

    def fechar_paragrafo():
        if paragrafo:
            out.append('<p>' + '<br>'.join(paragrafo) + '</p>')
            paragrafo.clear()

    for raw in str(texto or '').splitlines():
        if _linha_vazia(raw):
            fechar_paragrafo()
            if lista:
                out.append('</ul>'); lista = False
            continue
        linha = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', h(raw.strip()))
        if linha.startswith('- '):
            fechar_paragrafo()
            if not lista:
                out.append('<ul>'); lista = True
            out.append('<li>' + linha[2:].strip() + '</li>')
            continue
        if lista:
            out.append('</ul>'); lista = False
        if subtitulo(linha) is not None:
            fechar_paragrafo()
            out.append('<h4>' + subtitulo(linha) + '</h4>')
        else:
            paragrafo.append(linha)
    fechar_paragrafo()
    if lista:
        out.append('</ul>')
    return '\n'.join(out)


def descricao_simples(texto: str) -> str:
    """Descrição sem as marcações (## - **), para meta description, JSON-LD e feeds."""
    linhas = []
    for raw in str(texto or '').splitlines():
        if _linha_vazia(raw):
            continue
        linha = raw.strip()
        if subtitulo(linha) is not None:
            linha = subtitulo(linha)
        elif linha.startswith('- '):
            linha = linha[2:].strip()
        linhas.append(linha.replace('**', ''))
    return ' '.join(linhas)


def brl(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return 'R$ ' + f'{float(v):,.0f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return 'Sob consulta'


def local(item):
    x = item.get('localizacao') or {}
    return ', '.join(str(x[k]) for k in ('bairro', 'cidade', 'uf') if x.get(k))


ICONES = {
    'dormitorios': 'M2 18V6M2 14h20v4M22 14v-2a3 3 0 0 0-3-3h-8v5M6 11.5a1.5 1.5 0 1 0 0-.01',
    'suites': 'M5 21V4a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v17M3 21h18M14 12h.01',
    'banheiros': 'M4 12h16v3a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM6 12V5a2 2 0 0 1 4 0M7 20l-1 2M17 20l1 2',
    'vagas': 'M5 16h14M6 16l1.5-5h9L18 16M5 16v3M19 16v3',
    'area': 'M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7',
}
TIPO_ICONES = {
    'casa': 'M3 11l9-7 9 7M5 9.5V20h14V9.5M10 20v-5h4v5',
    'apartamento': 'M5 21V4a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v17M3 21h18M9 7h1M14 7h1M9 11h1M14 11h1M9 15h1M14 15h1',
    'terreno': 'M3 7V3h4M17 3h4v4M21 17v4h-4M7 21H3v-4M10 16V8l6 2.5-6 2.5',
    'sobrado': 'M4 21V10l8-7 8 7v11M2 21h20M9 21v-4h6v4M9 10h1M14 10h1',
    'cobertura': 'M6 21V9h12v12M4 21h16M4 9h16M8 9V6h8v3M10 13h1M13 13h1M10 17h1M13 17h1',
    'studio': 'M4 11V8a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v3M2 13a2 2 0 0 1 4 0v2h12v-2a2 2 0 0 1 4 0v4H2zM5 17v2M19 17v2',
    'comercial': 'M3 9l2-5h14l2 5M3 9a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0M5 12v9h14v-9M10 21v-5h4v5',
}
TIPO_SINONIMOS = {'estudio': 'studio', 'stúdio': 'studio', 'kitnet': 'studio', 'loja': 'comercial', 'sala': 'comercial', 'sala comercial': 'comercial', 'lote': 'terreno'}
FAIXA_ICONES = {'local': 'M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21zM12 7.5a2 2 0 1 1 0 4 2 2 0 0 1 0-4z'}
CATEGORIAS = {'venda': 'Venda', 'lancamento': 'Lançamento', 'aluguel': 'Aluguel', 'locacao': 'Locação'}
# Logo do WhatsApp do botão flutuante: ícone 'fab fa-whatsapp' do Font Awesome Free 6.7.2 (CC BY 4.0), embutido sem carregar a biblioteca.
ZAP_FAB = '<svg class="zap-ico" width="30" height="30" viewBox="0 0 448 512" fill="currentColor" aria-hidden="true"><path d="M380.9 97.1C339 55.1 283.2 32 223.9 32c-122.4 0-222 99.6-222 222 0 39.1 10.2 77.3 29.6 111L0 480l117.7-30.9c32.4 17.7 68.9 27 106.1 27h.1c122.3 0 224.1-99.6 224.1-222 0-59.3-25.2-115-67.1-157zm-157 341.6c-33.2 0-65.7-8.9-94-25.7l-6.7-4-69.8 18.3L72 359.2l-4.4-7c-18.5-29.4-28.2-63.3-28.2-98.2 0-101.7 82.8-184.5 184.6-184.5 49.3 0 95.6 19.2 130.4 54.1 34.8 34.9 56.2 81.2 56.1 130.5 0 101.8-84.9 184.6-186.6 184.6zm101.2-138.2c-5.5-2.8-32.8-16.2-37.9-18-5.1-1.9-8.8-2.8-12.5 2.8-3.7 5.6-14.3 18-17.6 21.8-3.2 3.7-6.5 4.2-12 1.4-32.6-16.3-54-29.1-75.5-66-5.7-9.8 5.7-9.1 16.3-30.3 1.8-3.7.9-6.9-.5-9.7-1.4-2.8-12.5-30.1-17.1-41.2-4.5-10.8-9.1-9.3-12.5-9.5-3.2-.2-6.9-.2-10.6-.2-3.7 0-9.7 1.4-14.8 6.9-5.1 5.6-19.4 19-19.4 46.3 0 27.3 19.9 53.7 22.6 57.4 2.8 3.7 39.1 59.7 94.8 83.8 35.2 15.2 49 16.5 66.6 13.9 10.7-1.6 32.8-13.4 37.4-26.4 4.6-13 4.6-24.1 3.2-26.4-1.3-2.5-5-3.9-10.5-6.6z"/></svg>'
CARAC_VISIVEIS = 6
MINI = '132px'   # largura da miniatura na faixa: o navegador baixa a versão pequena da foto
MOSAICO_PEQ = '(max-width: 820px) 96px, 30vw'  # fotos 2–5: ocultas no celular, baixa a menor versão


def tipo_icone(tipo):
    t = str(tipo or '').strip().lower()
    t = TIPO_SINONIMOS.get(t, t)
    return TIPO_ICONES.get(t, TIPO_ICONES['casa'])


TARJAS = {'black_friday': 'BLACK FRIDAY', 'oportunidade': 'OPORTUNIDADE', 'baixou_preco': 'BAIXOU O PREÇO', 'lancamento': 'LANÇAMENTO'}


def disponibilidade(item):
    v = item.get('disponibilidade') or (item.get('feeds') or {}).get('disponibilidade') or 'in_stock'
    return v if v in ('in_stock', 'out_of_stock', 'sold') else 'in_stock'


def selo(item):
    """Tarja diagonal: vendido e indisponível têm prioridade sobre a tarja de destaque."""
    d = disponibilidade(item)
    if d == 'sold': return ('vendido', 'VENDIDO')
    if d == 'out_of_stock': return ('indisponivel', 'INDISPONÍVEL')
    t = str(item.get('tarja') or '')
    if t in TARJAS: return (t, TARJAS[t])
    texto = str(item.get('tarjaTexto') or '').strip().upper()[:20]
    if t == 'personalizada' and texto: return ('personalizada', texto)
    return None


def tarja_html(item):
    s = selo(item)
    return f'<span class="tarja tarja--{s[0]}">{h(s[1])}</span>' if s else ''


TIPOS_SEM_COMODOS = {'terreno', 'lote', 'area', 'área', 'area rural', 'área rural'}


def sem_comodos(item):
    """5.3.0: terreno/lote não exibe dormitórios, suítes, banheiros e vagas (evita dado incoerente no site e no Google)."""
    return str(item.get('tipo') or '').strip().lower() in TIPOS_SEM_COMODOS


def comodo(item, campo):
    """Valor do cômodo para exibir; None quando o tipo não tem cômodos."""
    return None if sem_comodos(item) else item.get(campo)


def estado_classe(item):
    return {'sold': 'estado-vendido', 'out_of_stock': 'estado-indisponivel'}.get(disponibilidade(item), '')


AVISO_VALORES = 'Valores sujeitos a alteração sem aviso prévio. Consulte tabela com condições.'


def preco_html(item):
    if disponibilidade(item) == 'sold':
        return '<b class="price price-vendido">Vendido</b>'
    ant, atual = item.get('precoAnterior'), item.get('preco')
    velho = f'<s class="price-old">{brl(ant)}</s>' if isinstance(ant, (int, float)) and isinstance(atual, (int, float)) and ant > atual else ''
    return f'{velho}<b class="price">{brl(atual)}</b>'


def _faixa(item):
    """Faixa abaixo dos dados: tipo, código, localização e valor. Campo vazio não aparece."""
    partes = []
    tipo = str(item.get('tipo') or '').strip()
    if tipo:
        partes.append(f'<div class="fi">{icone(tipo_icone(tipo))}<b>{h(tipo)}</b><span>Tipo</span></div>')
    ref = str(item.get('id') or '').strip()
    if ref:
        partes.append(f'<div class="fi fi-codigo"><b>{h(ref)}</b><span>Código</span></div>')
    x = item.get('localizacao') or {}
    nomes = [str(x[k]).strip() for k in ('bairro', 'cidade', 'uf') if str(x.get(k) or '').strip()]
    if nomes:
        partes.append(f'<div class="fi fi-local">{icone(FAIXA_ICONES["local"])}<b>{h(nomes[0])}</b><span>{h(", ".join(nomes[1:]))}</span></div>')
    cat = CATEGORIAS.get(str(item.get('categoria') or '').strip().lower(), '')
    partes.append(f'<div class="fi-valor">{preco_html(item)}' + (f'<span>{h(cat)}</span>' if cat else '') + botao_simule(item) + '</div>')
    aviso = '' if disponibilidade(item) == 'sold' else f'<p class="aviso-valores">{h(AVISO_VALORES)}</p>'
    return '<div class="faixa-info">' + ''.join(partes) + '</div>' + aviso


def botao_simule(item):
    """5.4.3: botão abaixo do valor que leva ao simulador (mesmas regras do simulador: sem comercial e sem vendido)."""
    if disponibilidade(item) == 'sold' or 'comercial' in str(item.get('tipo') or '').lower():
        return ''
    return '<a class="btn btn-accent btn-simule" href="#simulador">Simule</a>'


def icone(caminho, tam=20, cls='ico'):
    return (f'<svg class="{cls}" width="{tam}" height="{tam}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="{caminho}"/></svg>')


def _galeria(item):
    fotos = item.get('imagens') or []
    if not fotos:
        return (f'<div class="gal single"><div class="ph main"><img src="{RAIZ_REL}assets/img/sem-imagem.svg" alt="Imagem indisponível" width="960" height="600">'
                '<span>Imagem indisponível</span></div></div>')
    legenda = lambda k: h(fotos[k].get('legenda') or f'Foto {k + 1}')
    total = f'<em>{len(fotos)} fotos</em>' if len(fotos) > 1 else ''
    mosaico = ''.join(
        f'<button class="ph{" main" if k == 0 else ""}" type="button" data-k="{k}" aria-label="Ampliar foto {k + 1}: {legenda(k)}">'
        f'{picture(fotos[k], item, k) if k == 0 else picture(fotos[k], item, k, MOSAICO_PEQ)}<span>{legenda(k)}</span>{total if k == 0 else ""}{tarja_html(item) if k == 0 else ""}</button>' for k in range(min(5, len(fotos))))
    # No celular, as fotos 2 a 5 saem do mosaico e entram na faixa (classe so-cel, oculta no computador).
    faixa = ''.join(
        f'<button class="gal-mini{" so-cel" if k < 5 else ""}" type="button" data-k="{k}" aria-label="Ampliar foto {k + 1}: {legenda(k)}">{picture(fotos[k], item, k, MINI)}</button>'
        for k in range(1, len(fotos)))
    faixa = f'<div class="gal-faixa{" so-cel" if len(fotos) <= 5 else ""}" role="group" aria-label="Mais fotos">{faixa}</div>' if faixa else ''
    return f'<div class="gal{" single" if len(fotos) == 1 else ""}" id="gal">{mosaico}</div>{faixa}'


def _carac_grupo(titulo, arr):
    itens = [x for x in (arr or []) if str(x).strip()]
    if not itens:
        return ''
    lis = ''.join(f'<li class="extra">{h(x)}</li>' if k >= CARAC_VISIVEIS else f'<li>{h(x)}</li>' for k, x in enumerate(itens))
    mais = (f'<button type="button" class="carac-mais" data-total="{len(itens)}" aria-expanded="false">Mostrar todos os {len(itens)} ↓</button>'
            if len(itens) > CARAC_VISIVEIS else '')
    return f'<div class="carac-grupo"><h3>{titulo} ({len(itens)})</h3><ul class="feat">{lis}</ul>{mais}</div>'


def _preco_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


UN_VISIVEIS = 8   # linhas visíveis por tabela; o resto abre em "Mostrar todos"


def grupos_do(item):
    """Grupos do imóvel (sem limite: condomínio, condomínio fechado, cidade…), sem repetição."""
    vistos, saida = set(), []
    for g in item.get('grupos') or []:
        gid = str((g or {}).get('id') or '').strip()
        if gid and gid not in vistos and str(g.get('nome') or '').strip():
            vistos.add(gid); saida.append(g)
    return saida


def unidades_grupo(item, todos, gid):
    """Imóveis do grupo gid, do menor preço ao maior (sem preço no fim). Vazio se o imóvel é o único do grupo."""
    lista = [e for e in (todos or []) if any(str(g.get('id')) == gid for g in grupos_do(e))]
    if not any(e.get('codigo') == item.get('codigo') for e in lista):
        lista.append(item)
    if len(lista) < 2:
        return []
    return sorted(lista, key=lambda e: (0 if _preco_num(e.get('preco')) else 1,
                                        e.get('preco') if _preco_num(e.get('preco')) else 0, int(str(e.get('id') or 0) or 0)))


def _tabela_grupo(item, g, lista):
    gid = str(g['id'])
    titulo = g.get('titulo') or g.get('nome')
    def tem(v): return v is not None and v != ''
    def area_de(e): return e.get('areaUtil') if e.get('areaUtil') is not None else e.get('areaTotal')
    # Coluna que nenhuma unidade preenche não aparece (ex.: loteamento sem dormitórios e vagas).
    cols = [c for c, f in (('Área', area_de), ('Dorm.', lambda e: e.get('dormitorios')), ('Vagas', lambda e: e.get('vagas')))
            if any(tem(f(e)) for e in lista)]
    def cel(v): return h(v) if tem(v) else '—'
    linhas = []
    for k, e in enumerate(lista):
        atual = e.get('codigo') == item.get('codigo')
        d = disponibilidade(e)
        cls = ('un-linha' + (' un-atual' if atual else '') + {'sold': ' un-vendida', 'out_of_stock': ' un-indisponivel'}.get(d, '')
               + (' un-extra' if k >= UN_VISIVEIS and not atual else ''))
        nome = e.get('unidade') or e.get('titulo') or e.get('tipo') or 'Imóvel'
        area = area_de(e)
        selo_un = {'sold': 'Vendido', 'out_of_stock': 'Indisponível'}.get(d)
        valor = f'<span class="un-selo">{selo_un}</span>' if selo_un else h(brl(e.get('preco')))
        acao = ('<span class="un-aqui"><i aria-hidden="true"></i><span class="un-longo">Você está aqui</span><span class="un-curto">Aqui</span></span>' if atual
                else f'<a href="{RAIZ_REL}imoveis/{h(e["codigo"])}/" aria-label="Ver anúncio: {h(nome)}"><span class="un-longo">Ver anúncio →</span><span class="un-curto">Ver →</span></a>')
        corrente = ' aria-current="page"' if atual else ''
        linhas.append(f'<tr class="{cls}"{corrente}>'
                      f'<th scope="row"><span class="un-nome">{h(nome)}</span><span class="un-tipo">{h(e.get("tipo") or "Imóvel")}</span></th>'
                      f'<td class="un-valor">{valor}</td>'
                      + (f'<td>{cel(f"{area} m²" if tem(area) else None)}</td>' if 'Área' in cols else '')
                      + (f'<td>{cel(e.get("dormitorios"))}</td>' if 'Dorm.' in cols else '')
                      + (f'<td class="un-vagas">{cel(e.get("vagas"))}</td>' if 'Vagas' in cols else '') +
                      f'<td class="un-acao">{acao}</td></tr>')
    mais = (f'<button type="button" class="un-mais" data-total="{len(lista)}" aria-expanded="false">Mostrar todos os {len(lista)} ↓</button>'
            if len(lista) > UN_VISIVEIS else '')
    sub = ' · '.join(x for x in (g.get('tipo') or '', f'{len(lista)} imóveis') if x)
    return (f'<section class="box imovel-unidades" aria-labelledby="un-{h(gid)}"><h3 id="un-{h(gid)}">{h(titulo)}</h3>'
            f'<p class="un-sub">{h(sub)}</p>'
            '<div class="un-tabela-wrap"><table class="un-tabela"><thead><tr><th scope="col"><span class="un-nome">Imóvel</span><span class="un-tipo">Tipo</span></th><th scope="col">Valor</th>'
            + ''.join(('<th scope="col" class="un-vagas">' if c == 'Vagas' else '<th scope="col">') + c + '</th>' for c in cols) +
            '<th scope="col"><span class="sr-only">Anúncio</span></th></tr></thead>'
            f'<tbody>{"".join(linhas)}</tbody></table></div>{mais}</section>')


def unidades_html(item, todos):
    """Uma tabela por grupo do imóvel, logo depois do mapa (igual a unidadesHTML no main.js)."""
    tabelas = []
    for g in grupos_do(item):
        lista = unidades_grupo(item, todos, str(g['id']))
        if lista:
            tabelas.append(_tabela_grupo(item, g, lista))
    return f'<div class="imovel-unidades-lista">{"".join(tabelas)}</div>' if tabelas else ''


def links_local(item):
    """5.1.0: links do anúncio para a página do bairro e da cidade (quando elas existem)."""
    pl = item.get('paginasLocal') or {}
    itens = []
    if pl.get('bairro'):
        b = pl['bairro']
        itens.append(f'<a href="{RAIZ_REL}{h(b["caminho"])}">Imóveis no {h(b["nome"])} →</a>')
    if pl.get('cidade'):
        c = pl['cidade']
        itens.append(f'<a href="{RAIZ_REL}{h(c["caminho"])}">Imóveis em {h(c["nome"])} →</a>')
    return f'<p class="loc-links">{"".join(itens)}</p>' if itens else ''


def trilha_html(item):
    """5.3.0: trilha visível (Início › Cidade › Bairro › Imóvel), igual ao BreadcrumbList do JSON-LD."""
    pl = item.get('paginasLocal') or {}
    passos = [('Início', RAIZ_REL)] + [(pl[k]['nome'], RAIZ_REL + pl[k]['caminho']) for k in ('cidade', 'bairro') if pl.get(k)]
    itens = ''.join(f'<li><a href="{h(u)}">{h(n)}</a></li>' for n, u in passos)
    itens += f'<li><span aria-current="page">{h(item.get("titulo"))}</span></li>'
    return f'<nav class="loc-trilha imovel-trilha" aria-label="Você está em"><ol>{itens}</ol></nav>\n'


def detalhe(item, todos=None):
    info = identificacao(item, todos)
    resumo = f'<p class="ref-imovel">{h(info)}</p>' if info else ''
    def m2(v):
        return f'{v} m²' if v is not None else None
    valores = [(comodo(item, 'dormitorios'), 'Dormitórios', 'dormitorios'), (comodo(item, 'suites'), 'Suítes', 'suites'),
               (comodo(item, 'banheiros'), 'Banheiros', 'banheiros'), (comodo(item, 'vagas'), 'Vagas', 'vagas'),
               (m2(item.get('areaTotal')), 'Área total', 'area'), (m2(item.get('areaUtil')), 'Área útil', 'area')]
    # Campo vazio não aparece (antes: "Não informado").
    stats = ''.join(f'<div>{icone(ICONES[i])}<b>{h(v)}</b><span>{h(r)}</span></div>' for v, r, i in valores if v is not None)
    stats = f'<div class="stats">{stats}</div>' if stats else ''
    grupos = _carac_grupo('No imóvel', item.get('caracteristicasImovel')) + _carac_grupo('No condomínio', item.get('caracteristicasCondominio'))
    caracteristicas = f'<aside class="box carac" aria-label="Características"><h2>Características</h2>{grupos}</aside>' if grupos else ''
    anunc = item.get('anunciante') or {}
    zap = ''.join(c for c in str(anunc.get('whatsapp') or '') if c.isdigit())
    flutuante = ''
    if len(zap) >= 10:
        texto = quote(f'Olá! Tenho interesse no imóvel {item["id"]} anunciado no Imoplace.')
        link = f'https://wa.me/{zap}?text={texto}'
        contato = f'<a class="btn btn-accent" id="whatsapp" href="{link}" target="_blank" rel="noopener noreferrer">Chamar no WhatsApp</a>'
        nota = ('Este imóvel já foi vendido. Procurando algo parecido? Fale com a gente.' if disponibilidade(item) == 'sold'
                else 'Solicite mais informações diretamente ao anunciante.')
        # Botão fixo: fica sempre na tela (o imovel.js só esconde com o visualizador de fotos aberto).
        flutuante = (f'<a class="zap-flutuante" href="{link}" target="_blank" rel="noopener noreferrer" aria-label="Chamar no WhatsApp" '
                     f'title="Chamar no WhatsApp">{ZAP_FAB}</a>')
    else:
        contato = '<button class="btn btn-accent" disabled>Contato indisponível</button>'
        nota = ''
    creci = f'<span class="where">CRECI {h(anunc["creci"])}</span>' if anunc.get('creci') else ''
    endereco = (item.get('localizacao') or {}).get('endereco') or local(item)
    consulta_mapa = str(endereco or '').strip()
    mapa = (
        '<div class="map"><iframe title="Mapa da localização do imóvel" '
        'src="https://www.google.com/maps?q=' + h(quote(consulta_mapa + ', Brasil', safe='')) + '&amp;output=embed" '
        'loading="lazy" referrerpolicy="no-referrer-when-downgrade" '
        'allowfullscreen></iframe></div>'
    ) if consulta_mapa else ''
    locais = links_local(item)
    localizacao = (f'<div class="box imovel-mapa"><h3>Localização</h3>{mapa}<div class="where">{h(endereco)}</div>{locais}</div>' if consulta_mapa
                   else (f'<div class="box imovel-mapa"><h3>Localização</h3>{locais}</div>' if locais else ''))
    # Valores: o preço já está no topo; linha sem valor não aparece, e o quadro some se não sobrar nenhuma.
    linhas = []
    if isinstance(item.get('preco'), (int, float)) and item.get('areaTotal'):
        linhas.append(('Preço por m²', brl(item['preco'] / item['areaTotal'])))
    for campo, rotulo in (('condominio', 'Condomínio'), ('iptuAnual', 'IPTU anual')):
        if isinstance(item.get(campo), (int, float)) and not isinstance(item.get(campo), bool):
            linhas.append((rotulo, brl(item[campo])))
    valores_box = ('<div class="box imovel-valores"><h3>Valores</h3><dl class="vals">' + ''.join(f'<dt>{r}</dt><dd>{v}</dd>' for r, v in linhas) + '</dl></div>') if linhas else ''
    return f'''{trilha_html(item)}<a class="back" href="{RAIZ_REL}#imoveis">← Voltar aos resultados</a>
{_galeria(item)}
{stats}
{_faixa(item)}
<div class="dhead"><h1 class="dt">{h(item['titulo'])}</h1></div>{resumo}
<div class="imovel-layout">
<div class="box imovel-sobre"><h3>Sobre o imóvel</h3><div class="imovel-texto">{descricao_html(item.get('descricao')) or '<p>Descrição não cadastrada.</p>'}</div></div>
{valores_box}
{multimidia(item)}
{localizacao}
{unidades_html(item, todos)}
<div class="imovel-barra">{caracteristicas}<aside class="aside box"><div class="adv"><div class="av">I</div><div><b>{h(anunc.get('nome') or 'Imoplace')}</b>{creci}</div></div>{f'<p class="small-note">{h(nota)}</p>' if nota else ''}{contato}<div class="ref">Código do imóvel: {h(item['id'])}</div></aside><div class="box imoplace-lead" data-lead-property="{h(item['id'])}" hidden></div></div>
</div>{flutuante}'''


def _numero(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
        return None
    return int(v) if float(v).is_integer() else v


def dados_estruturados(item, conf, url, descricao):
    """JSON-LD do anúncio: RealEstateListing (a página) + o imóvel em si + trilha de navegação."""
    base = conf['urlPublica']
    loc = item.get('localizacao') or {}
    fotos = [f'{base}/{imagem_seo(f)}' for f in (item.get('imagens') or [])]
    tipo = TIPOS_SCHEMA.get(str(item.get('tipo') or '').strip().lower(), 'Accommodation')
    endereco = {'@type': 'PostalAddress', 'addressLocality': loc.get('cidade'), 'addressRegion': loc.get('uf'),
                'addressCountry': 'BR'}
    imovel = {'@type': tipo, 'name': item['titulo'], 'address': {k: v for k, v in endereco.items() if v}}
    if fotos:
        imovel['image'] = fotos
    lat, lng = loc.get('lat'), loc.get('lng')
    if isinstance(lat, (int, float)) and isinstance(lng, (int, float)):
        imovel['geo'] = {'@type': 'GeoCoordinates', 'latitude': lat, 'longitude': lng}
    if tipo != 'Place':
        for campo, prop in (('dormitorios', 'numberOfBedrooms'), ('banheiros', 'numberOfBathroomsTotal')):
            if _numero(comodo(item, campo)) is not None:
                imovel[prop] = _numero(comodo(item, campo))
        area = _numero(item.get('areaUtil')) or _numero(item.get('areaTotal'))
        if area is not None:
            imovel['floorSize'] = {'@type': 'QuantitativeValue', 'value': area, 'unitCode': 'MTK'}
    anuncio = {'@type': 'RealEstateListing', '@id': url + '#anuncio', 'url': url, 'name': item['titulo'],
               'description': descricao, 'inLanguage': 'pt-BR', 'mainEntity': imovel}
    if fotos:
        anuncio['image'] = fotos
    if item.get('atualizadoEm'):
        anuncio['dateModified'] = item['atualizadoEm']
    preco = _numero(item.get('preco'))
    if preco is not None:
        anunc = item.get('anunciante') or {}
        oferta = {'@type': 'Offer', 'price': preco, 'priceCurrency': 'BRL', 'url': url,
                  'availability': 'https://schema.org/' + {'sold': 'SoldOut', 'out_of_stock': 'OutOfStock'}.get(disponibilidade(item), 'InStock')}
        if anunc.get('nome'):
            oferta['seller'] = {'@type': 'RealEstateAgent' if anunc.get('creci') else 'Person', 'name': anunc['nome']}
        anuncio['offers'] = oferta
    pl = item.get('paginasLocal') or {}
    passos = [('Início', base + '/')] + [(pl[k]['nome'], f'{base}/{pl[k]["caminho"]}') for k in ('cidade', 'bairro') if pl.get(k)]
    passos.append((item['titulo'], url))
    trilha = {'@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': k + 1, 'name': n, 'item': u} for k, (n, u) in enumerate(passos)]}
    return {'@context': 'https://schema.org', '@graph': [anuncio, trilha]}


def _titulo_seo(item):
    return (item.get('seo') or {}).get('titulo') or item['titulo']


def identificacao(item, todos):
    """Distingue anúncios com o mesmo título SEO sem inventar dados de unidade."""
    titulo = _titulo_seo(item)
    if not any(e.get('id') != item.get('id') and _titulo_seo(e) == titulo for e in (todos or [])):
        return ''
    util = item.get('areaUtil')
    area = util or item.get('areaTotal')
    tipo = 'útil' if util else 'total'
    metragem = f'{area:g}'.replace('.', ',') + f' m² de área {tipo} · ' if isinstance(area, (int, float)) and area > 0 else ''
    return metragem + f'Ref. {item["id"]}'


def pagina(item, conf, todos=None):
    base = conf['urlPublica']
    url = f'{base}/imoveis/{item["codigo"]}/'
    seo = item.get('seo') or {}
    info = identificacao(item, todos)
    titulo = ' | '.join(filter(None, [_titulo_seo(item), info, conf['nome']]))
    descricao = (seo.get('descricao') or descricao_simples(item.get('descricao')) or f'{item.get("tipo", "")} em {local(item)}').strip()
    descricao = ((info + '. ' if info else '') + descricao)[:160]
    indexar = conf['permitirIndexacao']
    fotos = item.get('imagens') or []
    og = f'\n<meta property="og:image" content="{h(base + "/" + imagem_social(fotos[0]))}">' if fotos else ''
    ld = json.dumps(dados_estruturados(item, conf, url, descricao), ensure_ascii=False).replace('<', '\\u003c')
    return f'''<!doctype html>
<html lang="pt-BR" data-root="{RAIZ_REL}" data-codigo="{h(item['codigo'])}">
<head>
<meta charset="utf-8">
<link rel="icon" href="/favicon.ico" sizes="48x48"><link rel="icon" type="image/png" sizes="96x96" href="/favicon-96x96.png"><link rel="apple-touch-icon" href="/apple-touch-icon.png">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{h(titulo)}</title>
<meta name="description" content="{h(descricao)}">
<meta name="robots" content="{ROBOTS_INDEX if indexar else 'noindex,follow'}">
<link rel="canonical" href="{h(url)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{h(url)}">
<meta property="og:title" content="{h(titulo)}">
<meta property="og:description" content="{h(descricao)}">{og}
<meta name="twitter:card" content="summary_large_image">
{social_tags(fotos,base)}
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:wght@500;700;800&family=Public+Sans:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{ativo("assets/css/style.css")}">
<link rel="stylesheet" href="{ativo("assets/css/simulador-imoplace.css")}">
<script type="application/ld+json">{ld}</script>
</head>
<body>
<header class="bar"><div class="wrap">
<a href="{RAIZ_REL}" class="logo" aria-label="Imoplace, página inicial"><img src="{RAIZ_REL}assets/img/logo.png" alt="" width="50" height="44"><span>Imoplace</span></a>
<nav aria-label="Principal"><a href="{RAIZ_REL}noticias/">Notícias</a><a href="{RAIZ_REL}#imoveis">Comprar</a><a href="{RAIZ_REL}?categoria=lancamento#imoveis">Lançamentos</a></nav>
<div class="actions"><a class="btn btn-accent" href="{RAIZ_REL}anunciar/">Anuncie seu imóvel</a></div>
</div></header>
<main class="wrap {estado_classe(item)}" id="det">{detalhe(item, todos)}</main>
<footer><div class="wrap"><span>© {h(conf.get('ano', '2026'))} Imoplace · imoplace.com.br · Corretor credenciado CRECI 83599F</span><span>Informações sujeitas a confirmação com o anunciante.</span></div></footer>
<script src="{ativo("assets/js/protecao.js")}"></script>
<script src="{ativo("assets/js/main.js")}"></script>
<script src="{ativo("assets/js/midias.js")}"></script>
<span id="monitor-imovel" data-imovel="{h(item['id'])}" hidden></span>
<script src="{ativo("assets/js/simulador-imoplace.js")}"></script>
<script src="{ativo("assets/js/imovel-lead.js")}"></script>
<script src="{ativo("assets/js/imovel.js")}"></script>
<script src="{ativo("assets/js/avatar.js")}"></script>
</body></html>
'''


def redirecionamento(destino_rel: str, conf) -> str:
    """Página antiga (slug ou categoria mudou) → nova URL, sem perder quem tinha o link."""
    url = f'{conf["urlPublica"]}/{destino_rel}'
    return f'''<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>Imóvel mudou de endereço</title>
<link rel="canonical" href="{h(url)}">
<meta http-equiv="refresh" content="0; url={h(url)}"></head>
<body><p>Este imóvel mudou de endereço: <a href="{h(url)}">{h(url)}</a></p></body></html>
'''


def picture(f,item,k,sizes="(max-width: 768px) 100vw, 60vw"):
    data=f.get('adaptativas') or {};fmts=data.get('formatos') or {}
    if data.get('incluirOriginal') and fmts.get('webp'):   # 5.4.0: a foto original é o maior candidato
        fmts={**fmts,'webp':fmts['webp']+[{'arquivo':f['arquivo'],'largura':data.get('largura',960),'mime':'image/webp'}]}
    fallback=fmts.get('jpg') or fmts.get('png') or []
    src=RAIZ_REL+(fallback[-1]['arquivo'] if fallback else f['arquivo'])
    sources=''.join('<source type="'+rows[0]['mime']+'" srcset="'+h(', '.join(RAIZ_REL+x['arquivo']+' '+str(x['largura'])+'w' for x in rows))+'" sizes="'+sizes+'">' for ext in ordem_formatos(fmts,data.get('preferido','webp')) for rows in [fmts[ext]])
    srcset=' srcset="'+h(', '.join(RAIZ_REL+x['arquivo']+' '+str(x['largura'])+'w' for x in fallback))+'" sizes="'+sizes+'"' if fallback else ''
    return '<picture>'+sources+'<img src="'+h(src)+'"'+srcset+' width="'+str(data.get('largura',960))+'" height="'+str(data.get('altura',600))+'" alt="'+h(f.get('alt') or item['titulo'])+'" loading="'+('eager' if k in (0,'eager') else 'lazy')+'" '+('fetchpriority="high" ' if k==0 else '')+'decoding="async"></picture>'


def midia_player(x):
    """Renderiza direto, sem botão: iframe com loading=lazy, vídeo nativo, panorama ou imagem."""
    modo,src,prop=alvo(x);st=estilo(prop);titulo=h(x['titulo'])
    if modo=='iframe':
        px=pixels(prop)
        escala=f' data-escala="{px[0]}x{px[1]}"' if px else ''
        tam=f' style="width:{px[0]}px;height:{px[1]}px"' if px else ''
        return f'<div class="midia-quadro"{escala}><iframe src="{h(src)}" title="{titulo}"{tam} loading="lazy" allow="{ALLOW}" allowfullscreen sandbox="{SANDBOX}" referrerpolicy="strict-origin-when-cross-origin"></iframe></div>'
    if modo=='video':
        capa=f' poster="{h(x["capa"])}"' if x.get('capa') else ''
        return f'<div class="midia-quadro"><video src="{h(src)}" controls playsinline preload="metadata"{capa}>Seu navegador não reproduz este vídeo.</video></div>'
    if modo=='panorama':
        return f'<div class="midia-quadro midia-panorama" data-panorama="{h(src)}"></div>'
    if modo=='imagem':
        return f'<div class="midia-quadro midia-imagem"><img src="{h(src)}" alt="{titulo}" loading="lazy" decoding="async"></div>'
    return ''


def carrossel(cards):
    """Um item: card simples. Dois ou mais: carrossel com setas ‹ › e contador."""
    if len(cards)<2: return ''.join(cards)
    n=len(cards)
    return ('<div class="midia-carrossel" data-carrossel><div class="mc-trilho" tabindex="0" aria-label="Mídias do imóvel, use as setas para navegar">'+''.join(cards)+'</div>'
            '<button type="button" class="mc-nav mc-prev" data-mc="-1" aria-label="Mídia anterior">‹</button>'
            '<button type="button" class="mc-nav mc-next" data-mc="1" aria-label="Próxima mídia">›</button>'
            f'<div class="mc-contador" aria-live="polite"><span data-mc-atual>1</span> / {n}</div></div>')


def multimidia(item):
    medias=colecao(item.get('midias')); links=colecao(item.get('links_externos'),links=True)
    cards=[]
    for x in medias:
        cards.append('<article class="midia-card"><h3>'+h(x['titulo'])+'</h3>'+('<p>'+h(x['descricao'])+'</p>' if x['descricao'] else '')+midia_player(x)+'<a class="midia-abrir" href="'+h(x['url'])+'" target="_blank" rel="noopener noreferrer">Abrir em nova aba ↗</a></article>')
    result='<section class="box" aria-label="Vídeos e tours"><h3>Vídeos e tours</h3>'+carrossel(cards)+'</section>' if cards else ''
    if links:
        result+='<button class="btn btn-line" type="button" data-open-links>Mais links ↗</button><dialog id="external-links" aria-labelledby="links-title"><h2 id="links-title">Acessos externos</h2><button type="button" class="btn btn-line" data-close-links>Fechar ✕</button>'+''.join('<p><a href="'+h(x['url'])+'" target="_blank" rel="noopener noreferrer">'+h(x['titulo'])+' ↗</a><br>'+h(x['descricao'])+'</p>' for x in links)+'</dialog>'
    return '<div id="multimidia" class="imovel-midias">'+result+'</div>'


def imagem_seo(f):
    formats=(f.get('adaptativas') or {}).get('formatos') or {}
    rows=formats.get('jpg') or formats.get('png') or []
    return rows[-1]['arquivo'] if rows else f['arquivo']


def imagem_social(f):
    return ((f.get('adaptativas') or {}).get('social') or {}).get('arquivo') or imagem_seo(f)


def social_tags(fotos,base):
    if not fotos:return ''
    social=(fotos[0].get('adaptativas') or {}).get('social') or {}
    url=h(base+'/'+imagem_social(fotos[0]))
    tags=f'<meta name="twitter:image" content="{url}">\n<meta property="og:image:alt" content="{h(fotos[0].get("alt") or "Imóvel")}">'
    if social:tags+='\n<meta property="og:image:type" content="image/jpeg">\n<meta property="og:image:width" content="1200">\n<meta property="og:image:height" content="630">'
    return tags
