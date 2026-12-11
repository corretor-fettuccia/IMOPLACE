"""5.1.0: páginas de cidade e bairro — cadastro do CORE, regras de página/índice, limpeza própria, sitemap e link no anúncio."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / 'scripts'))
import core_google  # noqa: E402
import gerador  # noqa: E402
import localidades  # noqa: E402
import paginas  # noqa: E402

CONF = {'nome': 'ImoPlace', 'urlPublica': 'https://imoplace.com.br', 'permitirIndexacao': True, 'ano': '2026'}
LOCAIS = {
    'cidades': [{'id': 'C1', 'nome': 'Canoas', 'uf': 'RS', 'slug': 'canoas', 'texto': 'Texto de Canoas.'},
                {'id': 'C2', 'nome': 'Porto Alegre', 'uf': 'RS', 'slug': 'porto-alegre', 'texto': ''}],
    'bairros': [{'id': 'B1', 'cidadeId': 'C1', 'nome': 'Fátima', 'slug': 'fatima', 'texto': '## O bairro\nTranquilo.', 'gerarPagina': True},
                {'id': 'B2', 'cidadeId': 'C1', 'nome': 'Mato Grande', 'slug': 'mato-grande', 'texto': 'Texto.', 'gerarPagina': True},
                {'id': 'B3', 'cidadeId': 'C1', 'nome': 'Centro', 'slug': 'centro', 'texto': 'Texto.', 'gerarPagina': False},
                {'id': 'B4', 'cidadeId': 'C2', 'nome': 'Menino Deus', 'slug': 'menino-deus', 'texto': '', 'gerarPagina': True}]}


def im(i, cidade, bairro, uf='RS', disp='in_stock', **extra):
    return dict({'id': str(i), 'codigo': f'apto-{i}', 'titulo': f'Apartamento {i}', 'tipo': 'Apartamento', 'preco': 100000 + i,
                 'categoria': 'venda', 'status': 'publicado', 'disponibilidade': disp, 'imagens': [], 'destaque': False, 'ordem': 0,
                 'atualizadoEm': f'2026-12-{10 + i % 5:02d}T10:00:00Z', 'dormitorios': 2.0, 'banheiros': 1, 'vagas': None, 'areaTotal': None,
                 'localizacao': {'cidade': cidade, 'bairro': bairro, 'uf': uf}}, **extra)


TODOS = [im(1, 'Canoas', 'Fátima'), im(2, 'CANOAS', 'fatima'), im(3, 'Canoas', 'Fatima'), im(4, 'Canoas', 'Fátima', disp='sold'),
         im(5, 'Canoas', 'Mato grande'), im(6, 'canoas', 'Centro'), im(7, 'Porto Alegre', 'Menino Deus'),
         im(8, 'Canoas', 'Reservas do lago'), im(9, 'Canoas', 'Fátima', uf='SP'), im(10, 'Esteio', 'Centro')]


class Localidades(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.site = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_correspondencia_tolerante_e_uf(self):
        cad = localidades.normalizar(LOCAIS)
        self.assertEqual(localidades.localizar(TODOS[1], cad)[1]['id'], 'B1')   # CANOAS / fatima
        self.assertEqual(localidades.localizar(TODOS[2], cad)[1]['id'], 'B1')   # sem acento
        self.assertEqual(localidades.localizar(TODOS[4], cad)[1]['id'], 'B2')   # "Mato grande"
        c, b = localidades.localizar(TODOS[7], cad)
        self.assertEqual((c['id'], b), ('C1', None))                            # bairro fora do cadastro
        self.assertEqual(localidades.localizar(TODOS[8], cad), (None, None))     # outra UF
        self.assertEqual(localidades.localizar(TODOS[9], cad), (None, None))     # cidade fora do cadastro

    def test_regras_de_pagina_e_indice(self):
        pags, links = localidades.planejar(TODOS, LOCAIS)
        self.assertEqual(set(pags), {'cidades/canoas/', 'cidades/canoas/fatima/', 'cidades/canoas/mato-grande/',
                                     'cidades/porto-alegre/', 'cidades/porto-alegre/menino-deus/'})
        self.assertEqual(len(pags['cidades/canoas/fatima/']['imoveis']), 3)       # vendido não conta
        self.assertTrue(pags['cidades/canoas/fatima/']['indexar'])                # 3 imóveis + texto
        self.assertFalse(pags['cidades/canoas/mato-grande/']['indexar'])          # 1 imóvel
        self.assertFalse(pags['cidades/porto-alegre/']['indexar'])                # sem texto
        self.assertNotIn('cidades/canoas/centro/', pags)                          # gerar página = NÃO
        self.assertEqual(links['apto-6'], {'cidade': {'nome': 'Canoas', 'uf': 'RS', 'caminho': 'cidades/canoas/'}})
        self.assertEqual(links['apto-1']['bairro']['caminho'], 'cidades/canoas/fatima/')
        self.assertIn('apto-4', links)                                            # vendido ainda aponta para o bairro
        self.assertNotIn('apto-10', links)

    def test_html_da_pagina(self):
        localidades.gerar(TODOS, LOCAIS, self.site, CONF)
        t = (self.site / 'cidades/canoas/fatima/index.html').read_text(encoding='utf-8')
        self.assertIn('<link rel="canonical" href="https://imoplace.com.br/cidades/canoas/fatima/">', t)
        self.assertIn('<meta name="robots" content="index,follow', t)
        self.assertIn('<title>3 imóveis à venda em Fátima, Canoas – RS | ImoPlace</title>', t)
        self.assertIn('href="/imoveis/apto-1/"', t)
        self.assertNotIn('apto-4', t)
        self.assertIn('Mato Grande <span>1</span>', t)                            # outros bairros da cidade
        self.assertIn('<b>2</b> dorm.', t)                                         # 2.0 → 2
        ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', t, re.S).group(1))
        tipos = [x['@type'] for x in ld['@graph']]
        self.assertEqual(tipos, ['CollectionPage', 'BreadcrumbList'])
        self.assertEqual(ld['@graph'][0]['mainEntity']['numberOfItems'], 3)
        self.assertEqual([x['name'] for x in ld['@graph'][1]['itemListElement']], ['Início', 'Canoas', 'Fátima'])
        m = (self.site / 'cidades/canoas/mato-grande/index.html').read_text(encoding='utf-8')
        self.assertIn('content="noindex,follow"', m)

    def test_limpeza_so_na_pasta_cidades(self):
        (self.site / 'imoveis/apto-1').mkdir(parents=True)
        (self.site / 'imoveis/apto-1/index.html').write_text('x')
        (self.site / 'cidades/esteio/centro').mkdir(parents=True)
        (self.site / 'cidades/esteio/centro/index.html').write_text('antiga')
        (self.site / 'cidades/lixo.txt').write_text('x')
        localidades.gerar(TODOS, LOCAIS, self.site, CONF)
        self.assertFalse((self.site / 'cidades/esteio').exists())
        self.assertFalse((self.site / 'cidades/lixo.txt').exists())
        self.assertTrue((self.site / 'imoveis/apto-1/index.html').is_file())
        # Bairro sai do cadastro de páginas: a página some na próxima execução.
        sem_mato = {'cidades': LOCAIS['cidades'], 'bairros': [b for b in LOCAIS['bairros'] if b['id'] != 'B2']}
        localidades.gerar(TODOS, sem_mato, self.site, CONF)
        self.assertFalse((self.site / 'cidades/canoas/mato-grande').exists())
        self.assertTrue((self.site / 'cidades/canoas/fatima/index.html').is_file())

    def test_sem_cadastro_nao_mexe(self):
        links = localidades.gerar(TODOS, LOCAIS, self.site, CONF)
        antes = sorted(p.as_posix() for p in (self.site / 'cidades').rglob('*'))
        self.assertEqual(localidades.gerar(TODOS, None, self.site, CONF), links)
        self.assertEqual(sorted(p.as_posix() for p in (self.site / 'cidades').rglob('*')), antes)

    def test_slug_fixo_vem_do_cadastro(self):
        renomeado = json.loads(json.dumps(LOCAIS))
        renomeado['bairros'][0]['nome'] = 'Nossa Senhora de Fátima'
        pags, _ = localidades.planejar([im(1, 'Canoas', 'Nossa Senhora de Fátima')], renomeado)
        self.assertIn('cidades/canoas/fatima/', pags)

    def test_sitemap_e_validacao(self):
        import validar
        ent = [dict(e) for e in TODOS if e['id'] in ('1', '2', '3', '5')]
        for e in ent:
            (self.site / 'imoveis' / e['codigo']).mkdir(parents=True)
            (self.site / 'imoveis' / e['codigo'] / 'index.html').write_text(f'data-codigo="{e["codigo"]}"')
        localidades.gerar(ent, LOCAIS, self.site, CONF)
        (self.site / 'catalogo.json').write_text(json.dumps({'contrato': 'imoplace-v1', 'total': len(ent), 'imoveis': ent}))
        gerador.gravar_sitemap(ent, self.site, CONF)
        sm = (self.site / 'sitemap.xml').read_text(encoding='utf-8')
        self.assertIn('<loc>https://imoplace.com.br/cidades/canoas/fatima/</loc>', sm)
        self.assertNotIn('mato-grande', sm)
        self.assertIn('<loc>https://imoplace.com.br/cidades/canoas/</loc>', sm)
        self.assertEqual([p for p in validar.validar(self.site, CONF) if 'cidades' in p or 'sitemap' in p], [])

    def test_link_no_anuncio_e_trilha(self):
        e = dict(TODOS[0], paginasLocal={'cidade': {'nome': 'Canoas', 'uf': 'RS', 'caminho': 'cidades/canoas/'},
                                         'bairro': {'nome': 'Fátima', 'caminho': 'cidades/canoas/fatima/'}},
                 localizacao={'cidade': 'Canoas', 'bairro': 'Fátima', 'uf': 'RS', 'endereco': 'Rua A'})
        html = paginas.detalhe(e, [e])
        self.assertIn('href="../../cidades/canoas/fatima/">Imóveis no Fátima →</a>', html)
        self.assertIn('href="../../cidades/canoas/">Imóveis em Canoas →</a>', html)
        ld = paginas.dados_estruturados(e, CONF, 'https://imoplace.com.br/imoveis/apto-1/', 'x')
        self.assertEqual([x['name'] for x in ld['@graph'][1]['itemListElement']], ['Início', 'Canoas', 'Fátima', 'Apartamento 1'])
        self.assertNotIn('loc-links', paginas.detalhe(TODOS[0], [TODOS[0]]))

    def test_feed_le_abas_do_core(self):
        tab = {'IMOVEIS': [], 'IMAGENS': [], 'GRUPOS': [],
               'CIDADES': [{'ID': 'C1', 'NOME': 'Canoas', 'UF': 'rs', 'SLUG': 'canoas', 'TEXTO': 'T', 'ATUALIZADO_EM': 'x'}, {'ID': '', 'NOME': 'X'}],
               'BAIRROS': [{'ID': 'B1', 'CIDADE_ID': 'C1', 'NOME': 'Fátima', 'SLUG': 'fatima', 'GERAR_PAGINA': 'NAO'}]}
        feed = core_google.montar_feed(tab, 'https://imoplace.com.br')
        self.assertEqual(feed['localidades']['cidades'][0]['uf'], 'RS')
        self.assertEqual(len(feed['localidades']['cidades']), 1)
        self.assertFalse(feed['localidades']['bairros'][0]['gerarPagina'])
        sem = core_google.montar_feed({'IMOVEIS': [], 'IMAGENS': [], 'GRUPOS': []}, 'https://imoplace.com.br')
        self.assertNotIn('localidades', sem)

    def test_css_existe(self):
        self.assertTrue((RAIZ / 'site/assets/css/localidades.css').is_file())
        self.assertIn('.loc-links', (RAIZ / 'site/assets/css/style.css').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
