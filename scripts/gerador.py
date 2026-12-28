"""ImoPlace — monta o site a partir do feed público + pendências da fila.

Regras:
- Imóvel na fila: usa as fotos da versão ATUAL (manifesto da integração) e baixa só o que falta.
- Imóvel fora da fila: usa as fotos já publicadas (feed), que já estão no repositório.
- Falha num imóvel isola só ele: mantém a versão anterior no site (se houver) e não confirma.
- Pastas e fotos que nenhum imóvel do catálogo usa são removidas; URL antiga de slug trocado deixa de existir (404).
"""
import hashlib
import os
import re
import shutil
from datetime import datetime, timezone
from xml.sax.saxutils import escape as xml_esc

import drive
import paginas
from comum import CONTRATO, RE_ARQUIVO, aviso, dentro, eh_webp, gravar, gravar_json, ler_json, log

RE_PASTA_ID = re.compile(r'-(\d+)$')


def _fotos_manifesto(item, pend):
    """Fotos ativas da versão atual, na ordem do site (capa primeiro)."""
    ativas = [i for i in pend.get('imagens') or [] if i.get('operacao') != 'excluir']
    capa = pend.get('capaId') or ''
    ativas.sort(key=lambda i: (0 if i['imagemId'] == capa else 1, i.get('ordem') or 0, i['imagemId']))
    fotos = []
    for n, i in enumerate(ativas, 1):
        fotos.append({
            'arquivo': f'{item["caminho"]}imagens/{i["arquivo"]}',
            'legenda': (i.get('legenda') or '').strip()[:80] or f'Foto {n}',
            'alt': (i.get('alt') or '').strip()[:160] or f'{item["titulo"]} — foto {n}',
            '_img': i,
        })
    return fotos


def _grupo(g):
    """Grupo do imóvel (loteamento/condomínio) no formato do catálogo; None se não houver."""
    if not isinstance(g, dict) or not str(g.get('id') or '').strip() or not str(g.get('nome') or '').strip():
        return None
    return {k: str(g.get(k) or '').strip() for k in ('id', 'nome', 'tipo', 'titulo')}


def _video(v):
    """5.0.0: opção de vídeo lida pelo imoplace-videos no catálogo público. Ausente = sem vídeo."""
    v = v if isinstance(v, dict) else {}
    gerar = bool(v.get('gerar'))
    quando = v.get('quando') if v.get('quando') in ('agora', 'agendado') else 'agora'
    saida = {'gerar': gerar, 'quando': quando if gerar else '', 'agendadoEm': str(v.get('agendadoEm') or '')[:25] if gerar else ''}
    narracao = str(v.get('narracao2') or '').strip()
    if gerar and narracao:   # 5.2.0: narração do segundo slide (texto livre, opcional)
        saida['narracao2'] = narracao
    return saida


def _entrada(item, fotos):
    """Formato que a vitrine (main.js / home.js / imovel.js) lê."""
    loc = item.get('localizacao') or {}
    return {
        'id': item['id'], 'codigo': item['codigo'], 'categoria': item['categoria'], 'status': 'publicado',
        'url': item.get('url') or '', 'destaque': bool(item.get('destaque')), 'tag': item.get('tag') or '',
        'ordem': item.get('ordem') or 0, 'atualizadoEm': item.get('atualizadoEm') or '',
        'tipo': item.get('tipo') or '', 'condicao': item.get('condicao') or '', 'titulo': item['titulo'],
        'descricao': item.get('descricao') or '', 'seo': item.get('seo') or {},
        'localizacao': {**{k: loc.get(k) for k in ('bairro', 'cidade', 'uf', 'endereco', 'lat', 'lng')},
                        **({'cep': loc['cep']} if loc.get('cep') else {})},   # 5.6.0: CEP do cadastro, quando preenchido
        'preco': item.get('preco'), 'condominio': item.get('condominio'), 'iptuAnual': item.get('iptuAnual'),
        'financiamento': bool(item.get('financiamento')), 'permuta': bool(item.get('permuta')),
        'documentacaoEmDia': bool(item.get('documentacaoEmDia')),
        'dormitorios': item.get('dormitorios'), 'suites': item.get('suites'), 'banheiros': item.get('banheiros'),
        'vagas': item.get('vagas'), 'areaTotal': item.get('areaTotal'), 'areaUtil': item.get('areaUtil'),
        'comodidades': item.get('comodidades') or [], 'caracteristicasImovel': item.get('caracteristicasImovel') or [],
        'caracteristicasCondominio': item.get('caracteristicasCondominio') or [],
        'anunciante': {k: (item.get('anunciante') or {}).get(k) or '' for k in ('nome', 'creci', 'whatsapp')},
        'feeds': item.get('feeds') or {},
        'disponibilidade': item.get('disponibilidade') or (item.get('feeds') or {}).get('disponibilidade') or 'in_stock',
        'vendidoEm': item.get('vendidoEm') or '', 'tarja': item.get('tarja') or '', 'tarjaTexto': item.get('tarjaTexto') or '',
        'precoAnterior': item.get('precoAnterior'),
        'grupos': [g for g in (_grupo(x) for x in item.get('grupos') or []) if g], 'unidade': str(item.get('unidade') or '')[:40],
        'video': _video(item.get('video')),
        'midias': item.get('midias') or [], 'links_externos': item.get('links_externos') or [],
        'imagens': [{'arquivo': f['arquivo'], 'legenda': f['legenda'], 'alt': f['alt'], **({'adaptativas': f['adaptativas']} if f.get('adaptativas') else {}), **({'matriz': f['matriz']} if f.get('matriz') else {})} for f in fotos],
    }


def baixar_fotos(fotos, site, stats):
    """Preserva a matriz enviada e cria WebP de compatibilidade, sem alterar a matriz."""
    from formatos_imagens import normalizar_formato, detectar_formato, abrir_pixels
    for f in fotos:
        img=f['_img'];alvo=site/f['arquivo']
        if not dentro(site,alvo):raise drive.FalhaDownload('Caminho de imagem inseguro')
        formato=normalizar_formato(img.get('formato') or 'webp')
        matriz=alvo if formato=='webp' else alvo.with_suffix('.'+formato)
        if matriz.is_file() and hashlib.sha256(matriz.read_bytes()).hexdigest()==img['sha256'] and alvo.is_file():
            if formato!='webp':f['matriz']=matriz.relative_to(site).as_posix()
            continue
        dados=drive.baixar(img['driveFileId'])
        if hashlib.sha256(dados).hexdigest()!=img['sha256']:raise drive.FalhaDownload('Hash da imagem diferente do arquivo enviado')
        try:
            if detectar_formato(dados)!=formato:raise ValueError('Conteúdo diferente do formato informado')
        except ValueError as exc:raise drive.FalhaDownload('Formato de imagem inválido') from exc
        gravar(matriz,dados)
        if formato!='webp':
            try:
                pixels=abrir_pixels(matriz)
                pixels.save(alvo,'WEBP',quality=82)
            except Exception as exc:raise drive.FalhaDownload('Não foi possível abrir a matriz de imagem') from exc
            f['matriz']=matriz.relative_to(site).as_posix()
        stats['transferidas']+=1;stats['bytes']+=len(dados)


def montar(feed_itens, pendencias, site, conf, aguardando=frozenset(), locais=None):
    """Gera catalogo.json, páginas, limpeza, sitemap, robots e feeds. Devolve o relatório do job.

    aguardando: IDs que seguem na fila para as próximas execuções (ex.: reconstrução em lotes).
    Se faltarem fotos de um deles, ele fica fora do site até a sua vez, sem bloquear os demais.
    """
    anterior = {i.get('id'): i for i in (ler_json(site / 'catalogo.json', {}) or {}).get('imoveis', []) if isinstance(i, dict)}
    pend = {p['imovelId']: p for p in pendencias}
    stats = {'transferidas': 0, 'bytes': 0}
    falhas, ok_ids, entradas = {}, set(), []

    def impedir_perda_publicacao(iid, motivo):
        # Falha fechada: uma entrada anterior só pode sair mediante baixa explícita na fila.
        # Nunca publicar um catálogo reduzido por ausência temporária do feed/fotos.
        if iid in anterior:
            raise RuntimeError(
                f'PUBLICACAO BLOQUEADA: imóvel {iid} já publicado ficaria fora do catálogo; {motivo}. '
                'Nenhuma baixa explícita foi confirmada. Restaure as fotografias ou corrija o feed.')


    def fotos_do_feed(item):
        fotos=[{'arquivo':f['arquivo'],'legenda':f.get('legenda') or '','alt':f.get('alt') or ''} for f in item.get('imagens') or []]
        anteriores={x['arquivo']:x for x in (anterior.get(item['id']) or {}).get('imagens',[])}
        for f in fotos:
            prev=(anteriores.get(f['arquivo']) or {}).get('matriz')
            candidates=[site/prev] if prev else [(site/f['arquivo']).with_suffix('.'+ext) for ext in ('jxl','jpeg','png')]
            found=next((p for p in candidates if dentro(site,p) and p.is_file()),None)
            if prev and not found:raise drive.FalhaDownload('Matriz ausente; solicite reconstrução a partir do Drive.')
            if found:f['matriz']=found.relative_to(site).as_posix()
        return fotos

    def completa(e):
        return bool(e and e.get('imagens')) and all((site / f['arquivo']).is_file() for f in e['imagens'])

    def no_ar(iid, item=None):
        """Versão que pode continuar no site sem pedido novo: a do catálogo anterior ou, se ele se perdeu,
        a montada do feed (fotos = versão publicada). Só vale se todas as fotos estão no repositório."""
        for e in (anterior.get(iid), _entrada(item, fotos_do_feed(item)) if item else None):
            if completa(e):
                return e
        return None

    for item in feed_itens:
        iid = item['id']
        if iid in pend:
            fotos = _fotos_manifesto(item, pend[iid])
            try:
                if not fotos:
                    raise drive.FalhaDownload('imóvel publicado sem fotos ativas')
                baixar_fotos(fotos, site, stats)
                entradas.append(_entrada(item, fotos))
                ok_ids.add(iid)
            except drive.FalhaDownload as e:
                falhas[iid] = str(e)
                aviso(f'Imóvel {iid}: {e}')
                manter = no_ar(iid, item)
                if manter:
                    entradas.append(manter)
                    log('site', f'imóvel {iid}: mantida a versão que já estava no site')
                else:
                    impedir_perda_publicacao(iid, 'falha ao recuperar as fotografias da versão anterior')
        elif 'versaoPublicada' in item and item.get('versao') != item['versaoPublicada']:
            # Alteração ainda não confirmada e fora da reserva deste job: o site mantém a última versão no ar.
            manter = no_ar(iid, item)
            if manter:
                entradas.append(manter)
                log('site', f'imóvel {iid}: alteração v{item.get("versao")} aguarda a fila; mantida a versão no ar')
            else:
                impedir_perda_publicacao(iid, 'alteração pendente sem versão anterior íntegra')
                log('site', f'imóvel {iid}: ainda sem versão completa no site; entra quando a fila processar')
        else:
            fotos = fotos_do_feed(item)
            faltando = [f['arquivo'] for f in fotos if not (site / f['arquivo']).is_file()]
            if faltando and iid in aguardando:
                # Exceção proposital à falha fechada: o imóvel está na fila ou na campanha de reconstrução (pedido
                # explícito). Sai do site só até a vez dele, quando as fotos voltam do Drive. Travar aqui impediria
                # a reconstrução de recuperar um repositório que perdeu fotos.
                log('site', f'imóvel {iid}: fotos ausentes, volta ao site quando a fila processar')
                continue
            if faltando:
                raise drive.FalhaDownload(f'Imóvel {iid}: {len(faltando)} foto(s) publicada(s) ausente(s): {faltando[:3]}. '
                                          'Interrompido para evitar anúncio incompleto. Se o repositório perdeu as fotos, rode a reconstrução.')
            entradas.append(_entrada(item, fotos))

    # Pendências que não estão no feed: saíram do site (baixado, rascunho, arquivado ou apagado).
    no_feed = {i['id'] for i in feed_itens}
    for iid, p in pend.items():
        if iid not in no_feed:
            if p.get('status') == 'publicado':
                falhas[iid] = 'imóvel publicado não apareceu no feed (dados mínimos ausentes?)'
                manter = no_ar(iid)
                if manter:
                    entradas.append(manter)
                    log('site', f'imóvel {iid}: fora do feed por dados incompletos; mantida a versão no ar')
                else:
                    impedir_perda_publicacao(iid, 'fora do feed e sem fotografias recuperáveis')
            else:
                ok_ids.add(iid)

    # Preservação: imóvel só sai do site por pedido explícito na fila (baixar, arquivar, excluir).
    # Sumiu do feed sem pedido (ex.: título apagado direto na planilha) → continua no ar, com aviso.
    for iid, e in anterior.items():
        if iid not in no_feed and iid not in pend:
            if completa(e):
                entradas.append(e)
                aviso(f'Imóvel {iid} sumiu do feed sem pedido na fila: mantido no site. Para retirar, use "Baixar" no painel; '
                      'se foi engano, corrija os dados (título, categoria) na planilha.')
            else:
                impedir_perda_publicacao(iid, 'desapareceu do feed e faltam fotografias da publicação anterior')

    from imagens_adaptativas import enriquecer
    enriquecer(entradas, site)
    entradas.sort(key=lambda e: (-int(bool(e['destaque'])), e.get('ordem') or 0, -int(e['id'])))
    # 5.1.0: páginas de cidade e bairro (pasta própria, limpeza própria) e o link do anúncio para elas.
    import localidades
    links = localidades.gerar(entradas, locais, site, conf)
    for e in entradas:
        e.pop('paginasLocal', None)
        if links.get(e['codigo']):
            e['paginasLocal'] = links[e['codigo']]
    # Publicação deve identificar uma execução nova, inclusive quando somente os arquivos do site mudarem.
    # O conteúdo permanece estável se a lista não mudou: evita commits desnecessários.
    anterior_catalogo = ler_json(site / 'catalogo.json', {}) or {}
    conteudo_estavel = anterior_catalogo.get('imoveis') == entradas
    publicado_em = (anterior_catalogo.get('geradoEm') if conteudo_estavel else None) or datetime.now(timezone.utc).isoformat(timespec='microseconds')
    catalogo = {'schemaVersao': 2, 'contrato': CONTRATO, 'geradoEm': publicado_em,
                'total': len(entradas), 'imoveis': entradas}
    gravar_json(site / 'catalogo.json', catalogo)

    for e in entradas:
        gravar(site / 'imoveis' / e['codigo'] / 'index.html', paginas.pagina(e, conf, entradas))
    limpar(entradas, site, conf)
    # Extras gerados na etapa [4/8] montar_extras.py.

    confirmar = {'imoveis': [], 'imagens': []}
    for iid in sorted(ok_ids):
        p = pend[iid]
        confirmar['imoveis'].append({'imovelId': iid, 'versao': p['versao'], 'noSite': iid in no_feed})
        for i in p.get('imagens') or []:
            if i.get('operacao') == 'excluir':
                confirmar['imagens'].append({'imagemId': i['imagemId'], 'versao': i['versao'], 'excluida': True})
            elif iid not in no_feed:
                confirmar['imagens'].append({'imagemId': i['imagemId'], 'versao': i['versao'], 'foraDoSite': True})
            else:
                confirmar['imagens'].append({'imagemId': i['imagemId'], 'versao': i['versao']})
    log('site', f'{len(entradas)} imóveis no catálogo; {len(ok_ids)} confirmáveis; {len(falhas)} com falha; '
                f'{stats["transferidas"]} foto(s) baixada(s), {stats["bytes"] / 1048576:.1f} MB')
    return {'confirmar': confirmar, 'falhas': [{'imovelId': k, 'erro': v} for k, v in sorted(falhas.items())],
            'transferidas': stats['transferidas'], 'bytes': stats['bytes'], 'geradoEm': catalogo['geradoEm'],
            'conferir': [{'pagina': f'imoveis/{e["codigo"]}/', 'fotos': [f['arquivo'] for f in e['imagens']]}
                         for e in entradas if e['id'] in ok_ids]}


def limpar(entradas, site, conf):
    """Limpa imagens órfãs; redireciona slugs antigos; elimina anúncios despublicados.

    Nunca altera arquivos fora da pasta controlada imoveis/.
    """
    base = site / 'imoveis'
    if not base.is_dir():
        return
    usados = {e['codigo']: e for e in entradas}
    por_id = {str(e['id']): e for e in entradas}
    for pasta in list(base.iterdir()):
        if not pasta.is_dir():
            continue
        if pasta.name in usados:
            refs = {f['arquivo'].rsplit('/', 1)[-1] for f in usados[pasta.name]['imagens']}
            refs |= {f['matriz'].rsplit('/',1)[-1] for f in usados[pasta.name]['imagens'] if f.get('matriz')}
            imgs = pasta / 'imagens'
            if imgs.is_dir():
                for arquivo in imgs.iterdir():
                    if arquivo.is_file() and arquivo.name not in refs:
                        arquivo.unlink()
                # 5.4.0: versões de variantes que nenhuma foto do anúncio usa mais (troca de foto ou de versão do gerador).
                adapt = imgs / 'adaptativas'
                if adapt.is_dir() and os.environ.get('IMOPLACE_IMAGENS_ADAPTATIVAS') != '0':
                    em_uso = {str((f.get('adaptativas') or {}).get('versaoConteudo') or '') for f in usados[pasta.name]['imagens']}
                    for versao in adapt.iterdir():
                        if versao.is_dir() and versao.name not in em_uso:
                            shutil.rmtree(versao)
            for extra in pasta.iterdir():
                if extra.name not in ('index.html', 'imagens'):
                    shutil.rmtree(extra) if extra.is_dir() else extra.unlink()
            continue
        # O ID permanece quando muda o título. Sempre aponte direto para a
        # página atual, inclusive depois de várias trocas de endereço.
        m = RE_PASTA_ID.search(pasta.name)
        novo = por_id.get(m.group(1)) if m else None
        if novo:
            destino = f'imoveis/{novo["codigo"]}/'
            aviso_html = paginas.redirecionamento(destino, conf)
            if set(pasta.iterdir()) != {pasta / 'index.html'}:
                shutil.rmtree(pasta)
            if gravar(pasta / 'index.html', aviso_html):
                log('limpeza', f'{pasta.name}: redirecionado para {destino}')
        else:
            shutil.rmtree(pasta)
            log('limpeza', f'{pasta.name}: despublicado e removido')


def indexacao_home(site, conf):
    home = site / 'index.html'
    if not home.is_file():
        return
    txt = home.read_text(encoding='utf-8')
    alvo = paginas.ROBOTS_INDEX if conf['permitirIndexacao'] else 'noindex,follow'
    novo = re.sub(r'<meta name="robots" content="[^"]*">', f'<meta name="robots" content="{alvo}">', txt, count=1)
    gravar(home, novo)


HOME_DESTAQUES = 12   # igual ao "Exibir 12 imóveis" padrão da home


def _ordem_home(entradas):
    """Mesma ordem padrão do home.js ("Mais relevantes"): destaque primeiro, depois disponível > indisponível > vendido."""
    pos = {'in_stock': 0, 'out_of_stock': 1, 'sold': 2}
    lista = sorted(entradas, key=lambda e: -int(bool(e.get('destaque'))))
    return sorted(lista, key=lambda e: pos.get(paginas.disponibilidade(e), 0))


def _bloco(txt, nome, conteudo):
    """Troca o trecho entre <!--imoplace:nome--> e <!--/imoplace:nome-->; devolve o texto sem mudança se faltar marcador."""
    ini, fim = f'<!--imoplace:{nome}-->', f'<!--/imoplace:{nome}-->'
    a, b = txt.find(ini), txt.find(fim)
    if a < 0 or b < a:
        return txt
    return txt[:a + len(ini)] + conteudo + txt[b:]


def home_estatica(site, entradas, conf):
    """5.3.0 SEO: a home já sai do servidor com os imóveis em destaque e os links das páginas de cidade.

    O home.js continua igual (filtros, paginação); ele só substitui estes cards quando o catálogo carrega.
    Assim o Google encontra os anúncios e as cidades no HTML, sem depender de JavaScript.
    """
    home = site / 'index.html'
    if not home.is_file():
        return
    import localidades
    txt = home.read_text(encoding='utf-8')
    ordem = _ordem_home(entradas)
    total = len(entradas)
    cards = ''.join(localidades._card(e) for e in ordem[:HOME_DESTAQUES])
    txt = _bloco(txt, 'destaques', cards)
    txt = _bloco(txt, 'contagem', f'{total} {"imóvel" if total == 1 else "imóveis"}')
    # Cidades: só as que têm página no ar, com a contagem de imóveis disponíveis.
    existentes = localidades.paginas_existentes(site)
    cidades = {}
    for e in entradas:
        c = (e.get('paginasLocal') or {}).get('cidade')
        if not c or c.get('caminho') not in existentes or paginas.disponibilidade(e) == 'sold':
            continue
        cidades.setdefault(c['caminho'], {'nome': c['nome'], 'uf': c.get('uf') or '', 'n': 0})['n'] += 1
    if cidades:
        itens = ''.join(f'<li><a href="/{paginas.h(cam)}">Imóveis em {paginas.h(c["nome"])} <span>{c["n"]}</span></a></li>'
                        for cam, c in sorted(cidades.items(), key=lambda x: (-x[1]['n'], localidades.chave(x[1]['nome']))))
        bloco = ('<section class="home-cidades" aria-labelledby="home-cidades-t"><h2 id="home-cidades-t">Imóveis à venda por cidade</h2>'
                 '<p>Veja todos os imóveis de cada cidade, com os bairros e as faixas de preço.</p>'
                 f'<ul>{itens}</ul></section>')
    else:
        bloco = ''
    txt = _bloco(txt, 'cidades', bloco)
    # 5.3.1: atalhos das cidades com mais imóveis, logo abaixo da busca.
    top = sorted(cidades.items(), key=lambda x: (-x[1]['n'], localidades.chave(x[1]['nome'])))[:4]
    atalhos = ('<nav class="atalhos-cidades" aria-label="Buscar por cidade"><span>Buscar em:</span>'
               + ''.join(f'<a href="/{paginas.h(cam)}">{paginas.h(c["nome"])}</a>' for cam, c in top) + '</nav>') if top else ''
    txt = _bloco(txt, 'atalhos', atalhos)
    gravar(home, txt)
    log('site', f'home: {min(total, HOME_DESTAQUES)} imóvel(is) e {len(cidades)} cidade(s) no HTML')


def _lastmod(*valores):
    """Data W3C da alteração mais recente (para <lastmod>); vazio se nenhuma data válida."""
    datas = []
    for v in valores:
        try:
            d = datetime.fromisoformat(str(v or '').replace('Z', '+00:00'))
        except ValueError:
            continue
        datas.append(d if d.tzinfo else d.replace(tzinfo=timezone.utc))
    if not datas:
        return ''
    return max(datas).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S+00:00')


def _url_sitemap(loc, lastmod='', extra=''):
    return '<url><loc>' + xml_esc(loc) + '</loc>' + (f'<lastmod>{lastmod}</lastmod>' if lastmod else '') + extra + '</url>'


def gravar_sitemap(entradas, site, conf):
    """sitemap.xml com <lastmod> real: o Google usa a data para decidir quando rastrear de novo.

    Imóvel: data de atualização (publicar, editar e trocar slug mudam a data).
    Notícia: atualização ou publicação. Home e /noticias/: a mais recente do conjunto.
    """
    base = conf['urlPublica']
    if conf['permitirIndexacao']:
        blog = (ler_json(site / 'noticias/catalogo.json', {}) or {}).get('artigos', [])
        mod_imoveis = [e.get('atualizadoEm') for e in entradas]
        mod_blog = [x.get('atualizadoEm') or x.get('publicadoEm') for x in blog]
        linhas = [_url_sitemap(base + '/', _lastmod(*mod_imoveis, *mod_blog))]
        linhas += [_url_sitemap(base + '/imoveis/' + e['codigo'] + '/', _lastmod(e.get('atualizadoEm')),
                                ''.join('<image:image><image:loc>' + xml_esc(base + '/' + paginas.imagem_seo(f)) + '</image:loc></image:image>' for f in e['imagens']))
                   for e in entradas]
        import localidades
        linhas += [_url_sitemap(u, m) for u, m in localidades.paginas_sitemap(site, base)]
        if blog and (site / 'noticias/index.html').is_file():
            linhas.append(_url_sitemap(base + '/noticias/', _lastmod(*mod_blog)))
        linhas += [_url_sitemap(base + '/noticias/' + x['codigo'] + '/', _lastmod(x.get('atualizadoEm'), x.get('publicadoEm'))) for x in blog]
        gravar(site / 'sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?>\n'
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
               + '\n'.join(linhas) + '\n</urlset>\n')
        extra = f'Sitemap: {base}/noticias/news.xml\n' if (site / 'noticias/news.xml').is_file() else ''
        gravar(site / 'robots.txt', f'User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n' + extra)
    else:
        (site / 'sitemap.xml').unlink(missing_ok=True)
        gravar(site / 'robots.txt', 'User-agent: *\nDisallow: /\n')


def _item_feed(e, conf, meta):
    base = conf['urlPublica']
    fotos = [f'{base}/{paginas.imagem_seo(f)}' for f in e['imagens']]
    disp = (e.get('feeds') or {}).get('disponibilidade') or 'in_stock'
    disp = 'in_stock' if disp == 'in_stock' else 'out_of_stock'   # vendido também sai como indisponível
    if meta:
        disp = 'in stock' if disp == 'in_stock' else 'out of stock'
    cond = 'used' if e.get('condicao') == 'Usado' else 'new'
    desc = (paginas.descricao_simples(e.get('descricao')) or e['titulo'])[:4900]
    extras = ''.join(f'<g:additional_image_link>{xml_esc(u)}</g:additional_image_link>' for u in fotos[1:11])
    return (f'<item><g:id>{xml_esc(e["id"])}</g:id><title>{xml_esc(e["titulo"][:150])}</title>'
            f'<description>{xml_esc(desc)}</description><link>{xml_esc(base + "/imoveis/" + e["codigo"] + "/")}</link>'
            f'<g:image_link>{xml_esc(fotos[0])}</g:image_link>{extras}<g:availability>{disp}</g:availability>'
            f'<g:price>{e["preco"]:.2f} BRL</g:price><g:condition>{cond}</g:condition>'
            f'<g:brand>{xml_esc((e.get("anunciante") or {}).get("nome") or conf["nome"])}</g:brand>'
            f'<g:product_type>{xml_esc("Imóveis > " + (e.get("tipo") or "Imóvel"))}</g:product_type></item>')


# 5.5.0: feed da Meta no formato de imóveis (catálogo "home listings").
META_TIPOS = {'apartamento': 'apartment', 'cobertura': 'apartment', 'casa': 'house', 'sobrado': 'house',
              'terreno': 'land', 'comercial': 'other'}
META_FOTOS = 10            # fotos por imóvel (a Meta aceita até 20)
META_LARGURA = 1080        # JPG gerado só para o feed (a Meta não aceita WebP)


def _foto_meta(f, site, base, usadas):
    """URL de um JPG da foto para a Meta. Usa o JPG que já existe; senão gera em meta-fotos/, uma vez só."""
    seo = paginas.imagem_seo(f)
    if seo.lower().endswith(('.jpg', '.jpeg', '.png', '.gif')):
        return f'{base}/{seo}'
    from PIL import Image, ImageOps
    src = site / f['arquivo']
    nome = hashlib.sha256(src.read_bytes()).hexdigest()[:16] + '.jpg'
    destino = site / 'meta-fotos' / nome
    usadas.add(nome)
    if not destino.is_file():
        destino.parent.mkdir(parents=True, exist_ok=True)
        try:
            with Image.open(src) as im:
                im = ImageOps.exif_transpose(im).convert('RGB')
                if im.width > META_LARGURA:
                    im = im.resize((META_LARGURA, round(im.height * META_LARGURA / im.width)), Image.Resampling.LANCZOS)
                im.save(destino, 'JPEG', quality=84, optimize=True, progressive=True)
        except Exception as exc:
            destino.unlink(missing_ok=True); usadas.discard(nome)
            log('feeds', f'Meta: foto não convertida para JPG ({f["arquivo"]}: {type(exc).__name__})')
            return None
    return f'{base}/meta-fotos/{nome}'


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return int(v) if float(v).is_integer() else v


_MUNICIPIOS = None


def coordenadas_cidade(cidade, uf):
    """5.5.1: sede do município (IBGE) para quando o imóvel não tem latitude e longitude no cadastro."""
    global _MUNICIPIOS
    if _MUNICIPIOS is None:
        import json
        from pathlib import Path
        _MUNICIPIOS = json.loads((Path(__file__).with_name('municipios_coordenadas.json')).read_text(encoding='utf-8'))
    import unicodedata
    nome = ''.join(c for c in unicodedata.normalize('NFD', str(cidade or '')) if not unicodedata.combining(c)).lower().strip()
    return (_MUNICIPIOS.get(str(uf or '').upper().strip()) or {}).get(nome)


# 5.5.1: busca de coordenadas no OpenStreetMap (Nominatim), gratuita. Regras do serviço: no máximo 1 consulta por
# segundo, identificação no User-Agent e resultado guardado (site/meta-geo.json), para não consultar de novo.
GEO_URL = 'https://nominatim.openstreetmap.org/search'
GEO_AGENTE = 'Imoplace/5.5 (+https://imoplace.com.br)'
GEO_MAX_POR_EXECUCAO = 25
_GEO = {'cache': None, 'site': None, 'feitas': 0, 'mudou': False}


def _geo_cache(site):
    if _GEO['cache'] is None or _GEO['site'] != site:
        _GEO.update(cache=ler_json(site / 'meta-geo.json', {}) or {}, site=site, feitas=0, mudou=False)
    return _GEO['cache']


def _geocodificar(consulta, site):
    """[lat, lng] da consulta, ou None. Resultado (inclusive 'não achou') fica guardado."""
    cache = _geo_cache(site)
    if consulta in cache:
        return cache[consulta]
    if _GEO['feitas'] >= GEO_MAX_POR_EXECUCAO or os.environ.get('IMOPLACE_GEOCODIFICAR') != '1':   # ligado só na publicação
        return None
    import json, time, urllib.parse, urllib.request
    if _GEO['feitas']:
        time.sleep(1.1)
    _GEO['feitas'] += 1
    url = GEO_URL + '?' + urllib.parse.urlencode({'q': consulta, 'format': 'json', 'limit': 1, 'countrycodes': 'br'})
    try:
        req = urllib.request.Request(url, headers={'User-Agent': GEO_AGENTE, 'Accept-Language': 'pt-BR'})
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read().decode('utf-8'))
        achou = [round(float(dados[0]['lat']), 6), round(float(dados[0]['lon']), 6)] if dados else None
    except Exception as exc:   # sem rede ou serviço fora: tenta de novo na próxima publicação
        log('feeds', f'Meta: busca de coordenadas falhou ({type(exc).__name__}); tento na próxima publicação')
        return None
    cache[consulta] = achou; _GEO['mudou'] = True
    return achou


def _dentro_da_cidade(c, cidade_c):
    """Descarta resultado a mais de ~40 km da sede da cidade (endereço ambíguo ou de outra cidade)."""
    return bool(c and cidade_c and abs(c[0] - cidade_c[0]) < 0.36 and abs(c[1] - cidade_c[1]) < 0.42)


def coordenadas_meta(e, site=None):
    """(lat, lng, origem). Ordem: cadastro; endereço público; bairro e cidade; sede da cidade (IBGE)."""
    loc = e.get('localizacao') or {}
    if isinstance(loc.get('lat'), (int, float)) and isinstance(loc.get('lng'), (int, float)):
        return loc['lat'], loc['lng'], 'cadastro'
    cidade, uf, bairro = loc.get('cidade'), loc.get('uf'), str(loc.get('bairro') or '').strip()
    sede = coordenadas_cidade(cidade, uf)
    if site is not None and cidade and uf:
        endereco = str(loc.get('endereco') or '').strip()
        so_bairro = {x.strip().lower() for x in (bairro, cidade, f'{bairro}, {cidade} - {uf}', f'{cidade} - {uf}') if x}
        tentativas = []
        tem_rua = any(ch.isdigit() for ch in endereco) or endereco.lower().startswith(
            ('rua', 'r.', 'av', 'estrada', 'rodovia', 'travessa', 'alameda', 'praça', 'praca', 'largo'))
        if endereco and endereco.lower() not in so_bairro and tem_rua:
            tentativas.append(('endereco', f'{endereco}, {cidade}, {uf}, Brasil'))
        if bairro:
            tentativas.append(('bairro', f'{bairro}, {cidade}, {uf}, Brasil'))
        for origem, consulta in tentativas:
            c = _geocodificar(consulta, site)
            if _dentro_da_cidade(c, sede):
                return c[0], c[1], origem
    return (sede[0], sede[1], 'cidade') if sede else (None, None, None)


def faltas_meta(e, site=None):
    """Campos que a Meta exige e o cadastro não tem (o imóvel fica fora do feed até completar)."""
    loc = e.get('localizacao') or {}
    lat = coordenadas_meta(e, site)[0]
    faltas = [n for n, ok in (('latitude/longitude (nem a cidade foi encontrada)', lat is not None),
                              ('cidade', bool(loc.get('cidade'))), ('UF', bool(loc.get('uf'))))
              if not ok]
    return faltas


def _listing_meta(e, conf, site, usadas):
    base = conf['urlPublica']
    loc = e.get('localizacao') or {}
    disp = (e.get('feeds') or {}).get('disponibilidade') or 'in_stock'
    disponibilidade = {'in_stock': 'for_sale', 'sold': 'recently_sold'}.get(disp, 'off_market')
    tipo = str(e.get('tipo') or '').strip().lower()
    lat, lng, _ = coordenadas_meta(e, site)
    desc = (paginas.descricao_simples(e.get('descricao')) or e['titulo'])[:5000]
    comp = [('addr1', loc.get('endereco') or loc.get('bairro')), ('city', loc.get('cidade')), ('region', loc.get('uf')),
            ('country', 'BR'), ('postal_code', loc.get('cep'))]
    endereco = ''.join(f'<component name="{n}">{xml_esc(str(v))}</component>' for n, v in comp if v)
    urls = [u for u in (_foto_meta(f, site, base, usadas) for f in e['imagens'][:META_FOTOS]) if u]
    if not urls:
        return ''
    fotos = ''.join(f'<image><url>{xml_esc(u)}</url></image>' for u in urls)
    campos = [('num_beds', _num(e.get('dormitorios'))), ('num_baths', _num(e.get('banheiros')))]
    extras = ''.join(f'<{n}>{v}</{n}>' for n, v in campos if v is not None and not paginas.sem_comodos(e))
    ano = e.get('anoConstrucao')
    if isinstance(ano, (int, float)) and 1800 < ano < 2100:
        extras += f'<year_built>{int(ano)}</year_built>'
    return (f'<listing><home_listing_id>{xml_esc(str(e["id"]))}</home_listing_id><name>{xml_esc(e["titulo"][:150])}</name>'
            f'<availability>{disponibilidade}</availability><description>{xml_esc(desc)}</description>'
            f'<address format="simple">{endereco}</address><latitude>{lat}</latitude><longitude>{lng}</longitude>'
            + (f'<neighborhood>{xml_esc(loc["bairro"])}</neighborhood>' if loc.get('bairro') else '')
            + fotos
            + f'<listing_type>{"new_construction" if e.get("categoria") == "lancamento" else "for_sale_by_agent"}</listing_type>'
            f'{extras}<price>{round(e["preco"])} BRL</price><property_type>{META_TIPOS.get(tipo, "other")}</property_type>'
            f'<url>{xml_esc(base + "/imoveis/" + e["codigo"] + "/")}</url></listing>')


def gravar_feed_meta(entradas, site, conf):
    """meta-produtos.xml no formato de imóveis da Meta. Entra imóvel marcado (PUBLICAR_META), com preço, foto e localização."""
    marcados = [e for e in entradas if (e.get('feeds') or {}).get('meta') and isinstance(e.get('preco'), (int, float))
                and e['preco'] > 0 and e['imagens']]
    origem = {e['id']: coordenadas_meta(e, site)[2] for e in marcados}
    fora = {e['id']: faltas_meta(e, site) for e in marcados if faltas_meta(e, site)}
    usadas = set()
    corpo = '\n'.join(x for x in (_listing_meta(e, conf, site, usadas) for e in marcados if e['id'] not in fora) if x)
    pasta = site / 'meta-fotos'
    if pasta.is_dir():   # JPGs de imóveis que saíram do feed ou trocaram de foto
        for arq in pasta.iterdir():
            if arq.is_file() and arq.name not in usadas:
                arq.unlink()
    gravar(site / 'meta-produtos.xml', '<?xml version="1.0" encoding="UTF-8"?>\n<listings>\n'
           f'<title>{xml_esc(conf["nome"])}</title><link rel="self" href="{xml_esc(conf["urlPublica"])}/meta-produtos.xml"/>\n'
           f'{corpo}\n</listings>\n')
    if _GEO['mudou']:
        gravar_json(site / 'meta-geo.json', dict(sorted(_GEO['cache'].items())))
    nomes = {'cadastro': 'do cadastro', 'endereco': 'pelo endereço', 'bairro': 'pelo bairro', 'cidade': 'pela sede da cidade'}
    resumo = ', '.join(f'{nomes[o]}: {sum(1 for i, x in origem.items() if x == o and i not in fora)}' for o in nomes
                       if any(x == o and i not in fora for i, x in origem.items()))
    log('feeds', f'meta-produtos.xml: {len(marcados) - len(fora)} imóvel(is) no formato de imóveis da Meta'
        + (f' (coordenadas {resumo})' if resumo else ''))
    for i, faltas in sorted(fora.items()):
        aviso(f'Meta: imóvel {i} marcado, mas fora do feed — falta {", ".join(faltas)} no cadastro')


def gravar_feeds(entradas, site, conf):
    """Google Merchant (RSS 2.0 com namespace g:) e Meta (imóveis). Entra só imóvel marcado, com preço e foto."""
    gravar_feed_meta(entradas, site, conf)
    for arquivo, chave, meta in (('merchant-produtos.xml', 'google', False),):
        itens = [e for e in entradas if (e.get('feeds') or {}).get(chave) and isinstance(e.get('preco'), (int, float))
                 and e['preco'] > 0 and e['imagens']]
        corpo = '\n'.join(_item_feed(e, conf, meta) for e in itens)
        gravar(site / arquivo, '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0">\n'
               f'<channel><title>{xml_esc(conf["nome"])}</title><link>{xml_esc(conf["urlPublica"])}/</link>'
               f'<description>Imóveis {xml_esc(conf["nome"])}</description>\n{corpo}\n</channel></rss>\n')
        log('feeds', f'{arquivo}: {len(itens)} imóvel(is)')
    from feed_creci import gravar_feed_creci   # 5.6.0: Portal CRECI, mesma marcação do marketplace
    try:
        gravar_feed_creci(entradas, site, conf)
    except Exception as exc:   # feed paralelo: nunca derruba a publicação nem os outros feeds
        aviso(f'CRECI: feed não atualizado ({type(exc).__name__}: {exc}); mantido o anterior')


def arquivo_valido(nome: str) -> bool:
    return bool(RE_ARQUIVO.match(nome))
