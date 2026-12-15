"""5.3.0 — SEO: home com destaques e cidades no HTML, trilha visível no anúncio, terreno sem cômodos."""
import json
import tempfile
import unittest
from pathlib import Path

import gerador
import localidades
import paginas

CONF = {'nome': 'Imoplace', 'urlPublica': 'https://imoplace.com.br', 'permitirIndexacao': True, 'ano': '2026'}

HOME = ('<html><body><h1>x</h1><span><!--imoplace:contagem-->Carregando...<!--/imoplace:contagem--></span>'
        '<div class="grid" id="grid"><!--imoplace:destaques--><!--/imoplace:destaques--></div>'
        '<!--imoplace:atalhos--><!--/imoplace:atalhos--><!--imoplace:cidades--><!--/imoplace:cidades--></body></html>')


def imovel(i, tipo='Apartamento', destaque=False, vendido=False, cidade=True, **extra):
    e = {'id': str(i), 'codigo': f'imovel-{i}', 'titulo': f'Imóvel {i}', 'tipo': tipo, 'preco': 300000 + i,
         'destaque': destaque, 'imagens': [], 'dormitorios': 2, 'banheiros': 1, 'vagas': 1, 'areaTotal': 60,
         'localizacao': {'cidade': 'Canoas', 'uf': 'RS', 'bairro': 'Centro'}}
    if vendido:
        e['feeds'] = {'disponibilidade': 'sold'}
    if cidade:
        e['paginasLocal'] = {'cidade': {'nome': 'Canoas', 'uf': 'RS', 'caminho': 'cidades/canoas/'},
                             'bairro': {'nome': 'Centro', 'caminho': 'cidades/canoas/centro/'}}
    e.update(extra)
    return e


class Home(unittest.TestCase):
    def montar(self, entradas, com_pagina_cidade=True):
        tmp = Path(tempfile.mkdtemp())
        (tmp / 'index.html').write_text(HOME, encoding='utf-8')
        if com_pagina_cidade:
            (tmp / 'cidades/canoas').mkdir(parents=True)
            (tmp / 'cidades/canoas/index.html').write_text('x', encoding='utf-8')
            (tmp / 'cidades/indice.json').write_text(json.dumps({'paginas': [{'caminho': 'cidades/canoas/', 'indexar': True}]}), encoding='utf-8')
        gerador.home_estatica(tmp, entradas, CONF)
        return (tmp / 'index.html').read_text(encoding='utf-8')

    def test_destaques_no_html_na_ordem_do_home_js(self):
        lista = [imovel(1), imovel(2, destaque=True), imovel(3, vendido=True, destaque=True)] + [imovel(i) for i in range(4, 20)]
        t = self.montar(lista)
        self.assertEqual(t.count('<article class="card'), gerador.HOME_DESTAQUES)
        self.assertLess(t.find('href="/imoveis/imovel-2/"'), t.find('href="/imoveis/imovel-1/"'))
        self.assertNotIn('imovel-3/', t)   # vendido vai para o fim, fora dos 12
        self.assertIn('<!--imoplace:contagem-->19 imóveis<!--/imoplace:contagem-->', t)
        self.assertNotIn('Carregando', t)

    def test_cidades_com_link_e_contagem_sem_vendidos(self):
        t = self.montar([imovel(1), imovel(2), imovel(3, vendido=True)])
        self.assertIn('<a href="/cidades/canoas/">Imóveis em Canoas <span>2</span></a>', t)
        self.assertIn('<h2 id="home-cidades-t">Imóveis à venda por cidade</h2>', t)
        self.assertIn('<span>Buscar em:</span><a href="/cidades/canoas/">Canoas</a></nav>', t)

    def test_sem_pagina_de_cidade_nao_cria_bloco(self):
        t = self.montar([imovel(1)], com_pagina_cidade=False)
        self.assertNotIn('home-cidades', t)

    def test_regerar_e_idempotente(self):
        lista = [imovel(1), imovel(2)]
        tmp = Path(tempfile.mkdtemp())
        (tmp / 'index.html').write_text(HOME, encoding='utf-8')
        gerador.home_estatica(tmp, lista, CONF)
        a = (tmp / 'index.html').read_text(encoding='utf-8')
        gerador.home_estatica(tmp, lista, CONF)
        self.assertEqual(a, (tmp / 'index.html').read_text(encoding='utf-8'))

    def test_home_sem_marcadores_fica_igual(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / 'index.html').write_text('<html>sem marcador</html>', encoding='utf-8')
        gerador.home_estatica(tmp, [imovel(1)], CONF)
        self.assertEqual((tmp / 'index.html').read_text(encoding='utf-8'), '<html>sem marcador</html>')

    def test_home_publicada_tem_marcadores_e_h1_com_palavra_chave(self):
        t = (Path(__file__).resolve().parents[2] / 'site/index.html').read_text(encoding='utf-8')
        for m in ('destaques', 'contagem', 'cidades'):
            self.assertIn(f'<!--imoplace:{m}-->', t)
            self.assertIn(f'<!--/imoplace:{m}-->', t)
        self.assertIn('<h1>Casas, apartamentos e terrenos à venda em Canoas, Porto Alegre e região</h1>', t)
        self.assertIn('simule a parcela no simulador localizado na parte inferior da página de cada imóvel', t)
        self.assertIn('Corretor credenciado CRECI 83599F</span>', t.split('<footer')[1])
        self.assertNotIn('CRECI', t.split('<footer')[0].split('</header>')[1])
        self.assertIn('<!--imoplace:atalhos-->', t)


class Anuncio(unittest.TestCase):
    def test_trilha_visivel(self):
        html = paginas.trilha_html(imovel(7))
        self.assertIn('<a href="../../">Início</a>', html)
        self.assertIn('<a href="../../cidades/canoas/">Canoas</a>', html)
        self.assertIn('<a href="../../cidades/canoas/centro/">Centro</a>', html)
        self.assertIn('<span aria-current="page">Imóvel 7</span>', html)

    def test_trilha_sem_localidade(self):
        html = paginas.trilha_html(imovel(8, cidade=False))
        self.assertIn('Início', html)
        self.assertNotIn('cidades/', html)

    def test_terreno_sem_comodos_no_site_e_no_schema(self):
        t = imovel(9, tipo='Terreno', dormitorios=5, banheiros=2, vagas=2, suites=1)
        self.assertTrue(paginas.sem_comodos(t))
        self.assertIsNone(paginas.comodo(t, 'dormitorios'))
        card = localidades._card(t)
        self.assertNotIn('dorm.', card)
        self.assertIn('m²', card)
        ld = json.dumps(paginas.dados_estruturados(t, CONF, 'https://imoplace.com.br/imoveis/x/', 'd'))
        self.assertNotIn('numberOfBedrooms', ld)

    def test_apartamento_mantem_comodos(self):
        a = imovel(10)
        self.assertFalse(paginas.sem_comodos(a))
        self.assertIn('dorm.', localidades._card(a))


if __name__ == '__main__':
    unittest.main()
