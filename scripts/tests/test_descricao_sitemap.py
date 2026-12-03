"""Descrição formatada do imóvel, sitemap com lastmod e aviso aos buscadores."""
import tempfile
import unittest
from pathlib import Path

import avisar_buscadores
import gerador
import paginas

CONF = {'nome': 'ImoPlace', 'urlPublica': 'https://imoplace.com.br', 'permitirIndexacao': True}


class TestDescricao(unittest.TestCase):
    def test_subtitulo_lista_paragrafo_e_negrito(self):
        html = paginas.descricao_html('## Destaques\n- 2 quartos\n- **piscina**\n\nTexto\nlinha 2')
        self.assertEqual(html, '<h4>Destaques</h4>\n<ul>\n<li>2 quartos</li>\n<li><strong>piscina</strong></li>\n</ul>\n'
                               '<p>Texto<br>linha 2</p>')

    def test_texto_antigo_sem_marcacao_e_linha_invisivel(self):
        html = paginas.descricao_html('Casa ampla.\nㅤ\n• 4 dormitórios\n• Garagem')
        self.assertEqual(html, '<p>Casa ampla.</p>\n<p>• 4 dormitórios<br>• Garagem</p>')

    def test_html_do_anunciante_e_escapado(self):
        self.assertNotIn('<script>', paginas.descricao_html('<script>x</script>\n## <b>t</b>'))

    def test_descricao_simples_sem_marcacao(self):
        self.assertEqual(paginas.descricao_simples('## Destaques\n- **piscina**\nㅤ\nfim'), 'Destaques piscina fim')


class TestSitemap(unittest.TestCase):
    def test_lastmod_por_imovel_e_home(self):
        with tempfile.TemporaryDirectory() as d:
            site = Path(d)
            e = {'codigo': 'casa-1001', 'atualizadoEm': '2026-12-01T10:00:00.000Z', 'imagens': []}
            gerador.gravar_sitemap([e], site, CONF)
            xml = (site / 'sitemap.xml').read_text(encoding='utf-8')
            self.assertIn('<loc>https://imoplace.com.br/imoveis/casa-1001/</loc><lastmod>2026-12-01T10:00:00+00:00</lastmod>', xml)
            self.assertIn('<loc>https://imoplace.com.br/</loc><lastmod>2026-12-01T10:00:00+00:00</lastmod>', xml)

    def test_sem_data_nao_gera_lastmod(self):
        with tempfile.TemporaryDirectory() as d:
            gerador.gravar_sitemap([{'codigo': 'casa-1001', 'imagens': []}], Path(d), CONF)
            self.assertNotIn('<lastmod>', (Path(d) / 'sitemap.xml').read_text(encoding='utf-8'))


class TestAvisarBuscadores(unittest.TestCase):
    def test_diferencas_novas_alteradas_e_removidas(self):
        antes = avisar_buscadores.ler_urls('<url><loc>https://x/a/</loc><lastmod>1</lastmod></url>'
                                           '<url><loc>https://x/b/</loc><lastmod>1</lastmod></url>'
                                           '<url><loc>https://x/velho/</loc></url>')
        depois = avisar_buscadores.ler_urls('<url><loc>https://x/a/</loc><lastmod>1</lastmod></url>'
                                            '<url><loc>https://x/b/</loc><lastmod>2</lastmod></url>'
                                            '<url><loc>https://x/novo/</loc></url>')
        self.assertEqual(avisar_buscadores.diferencas(antes, depois), ['https://x/b/', 'https://x/novo/', 'https://x/velho/'])


if __name__ == '__main__':
    unittest.main()
