"""5.0.0: opção de vídeo (imoplace-videos) no feed, no catálogo de imóveis e no de notícias."""
import unittest

import core_google
import gerador
import noticias


class Video500(unittest.TestCase):
    def test_feed_le_as_colunas_novas_pelo_nome(self):
        for c in ('VIDEO_GERAR', 'VIDEO_QUANDO', 'VIDEO_AGENDADO_EM'):
            self.assertIn(c, core_google.COLUNAS_NOVAS_IMOVEIS)

    def test_video_publico(self):
        v = core_google.video_publico
        self.assertEqual(v({}), {'gerar': False, 'quando': '', 'agendadoEm': ''})
        self.assertEqual(v({'VIDEO_GERAR': 'SIM'}), {'gerar': True, 'quando': 'agora', 'agendadoEm': ''})
        self.assertEqual(v({'VIDEO_GERAR': 'SIM', 'VIDEO_QUANDO': 'agendado', 'VIDEO_AGENDADO_EM': '2026-12-08T10:30'}),
                         {'gerar': True, 'quando': 'agendado', 'agendadoEm': '2026-12-08T10:30:00-03:00'})
        self.assertEqual(v({'VIDEO_GERAR': 'SIM', 'VIDEO_QUANDO': 'agendado', 'VIDEO_AGENDADO_EM': 'amanhã'})['quando'], 'agora')
        self.assertEqual(v({'VIDEO_GERAR': 'NAO', 'VIDEO_QUANDO': 'agendado', 'VIDEO_AGENDADO_EM': '2026-12-08T10:30'}),
                         {'gerar': False, 'quando': '', 'agendadoEm': ''})
        self.assertEqual(core_google._data_hora_video(46000.5), '2025-12-09T12:00:00-03:00')

    def test_catalogo_de_imoveis_leva_o_video(self):
        item = {'id': '7', 'codigo': 'casa-7', 'categoria': 'venda', 'titulo': 'Casa',
                'video': {'gerar': True, 'quando': 'agendado', 'agendadoEm': '2026-12-08T10:30:00-03:00'}}
        self.assertEqual(gerador._entrada(item, [])['video'], item['video'])
        sem = dict(item); sem.pop('video')
        self.assertEqual(gerador._entrada(sem, [])['video'], {'gerar': False, 'quando': '', 'agendadoEm': ''})

    def test_noticia_leva_o_video_so_com_capa(self):
        base = {'ID': 'nabcdefabcdef', 'SLUG': 'teste', 'TITULO': 'Teste', 'CORPO': 'Corpo', 'STATUS': 'publicado',
                'VIDEO_GERAR': 'SIM', 'VIDEO_QUANDO': 'agora'}
        self.assertEqual(noticias.artigo(dict(base, CAPA_URL='https://imoplace.com.br/pictures/a.jpg'))['video'],
                         {'gerar': True, 'quando': 'agora', 'agendadoEm': ''})
        self.assertFalse(noticias.artigo(base)['video']['gerar'])


if __name__ == '__main__':
    unittest.main()
