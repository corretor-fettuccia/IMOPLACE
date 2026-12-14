"""5.2.0: narração do segundo slide no vídeo do imóvel (feed e catálogo público)."""
import unittest

import core_google
import gerador
import noticias


class Narracao520(unittest.TestCase):
    def test_feed_le_a_coluna_nova_pelo_nome(self):
        self.assertIn('VIDEO_NARRACAO_2', core_google.COLUNAS_NOVAS_IMOVEIS)

    def test_video_do_imovel(self):
        v = core_google.video_imovel
        self.assertEqual(v({'VIDEO_GERAR': 'SIM', 'VIDEO_NARRACAO_2': ' Entrada de R$ 20 mil.\r\nParcela de R$ 1.500. '}),
                         {'gerar': True, 'quando': 'agora', 'agendadoEm': '', 'narracao2': 'Entrada de R$ 20 mil.\nParcela de R$ 1.500.'})
        self.assertEqual(v({'VIDEO_GERAR': 'SIM'}), {'gerar': True, 'quando': 'agora', 'agendadoEm': ''})
        self.assertEqual(v({'VIDEO_GERAR': 'NAO', 'VIDEO_NARRACAO_2': 'x'}), {'gerar': False, 'quando': '', 'agendadoEm': ''})
        longo = 'Sacada com churrasqueira e vista. ' * 200
        self.assertEqual(v({'VIDEO_GERAR': 'SIM', 'VIDEO_NARRACAO_2': longo})['narracao2'], longo.strip())

    def test_catalogo_leva_a_narracao(self):
        item = {'id': '7', 'codigo': 'casa-7', 'categoria': 'venda', 'titulo': 'Casa',
                'video': {'gerar': True, 'quando': 'agora', 'agendadoEm': '', 'narracao2': 'Entrada facilitada.'}}
        self.assertEqual(gerador._entrada(item, [])['video']['narracao2'], 'Entrada facilitada.')
        item['video']['gerar'] = False
        self.assertNotIn('narracao2', gerador._entrada(item, [])['video'])

    def test_noticias_nao_mudam(self):
        art = noticias.artigo({'ID': 'nabcdefabcdef', 'SLUG': 't', 'TITULO': 'T', 'CORPO': 'C', 'STATUS': 'publicado',
                               'CAPA_URL': 'https://imoplace.com.br/pictures/a.jpg', 'VIDEO_GERAR': 'SIM',
                               'VIDEO_NARRACAO_2': 'não entra'})
        self.assertEqual(art['video'], {'gerar': True, 'quando': 'agora', 'agendadoEm': ''})


if __name__ == '__main__':
    unittest.main()
