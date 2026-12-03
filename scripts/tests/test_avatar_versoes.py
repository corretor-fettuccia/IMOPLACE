"""Versão de CSS/JS nas páginas e regras do cachorrinho (duplo clique e rodapé alto no mobile)."""
import hashlib
import tempfile
import unittest
from pathlib import Path

from etapas import atualizar_versoes

RAIZ = Path(__file__).resolve().parents[2]


class TestVersoes(unittest.TestCase):
    def test_troca_hash_antigo_pelo_atual(self):
        with tempfile.TemporaryDirectory() as d:
            r = Path(d)
            (r / 'assets/js').mkdir(parents=True)
            (r / 'assets/js/avatar.js').write_text('novo', encoding='utf-8')
            (r / 'imoveis/x').mkdir(parents=True)
            pag = r / 'imoveis/x/index.html'
            pag.write_text('<script src="../../assets/js/avatar.js?v=0000000000"></script>', encoding='utf-8')
            self.assertEqual(atualizar_versoes(r), 1)
            v = hashlib.sha256(b'novo').hexdigest()[:10]
            self.assertIn(f'../../assets/js/avatar.js?v={v}', pag.read_text(encoding='utf-8'))
            self.assertEqual(atualizar_versoes(r), 0)


class TestAvatar(unittest.TestCase):
    def test_duplo_clique_esconde_na_sessao_e_rodape_alto(self):
        js = (RAIZ / 'site/assets/js/avatar.js').read_text(encoding='utf-8')
        self.assertIn("addEventListener('dblclick', esconder)", js)
        self.assertIn('sessionStorage', js)
        self.assertIn('Cãozinho escondido', js)
        self.assertIn('body.imo-com-avatar>footer{padding-bottom', js)
        self.assertIn('GAP_MOBILE = 190', js)


if __name__ == '__main__':
    unittest.main()
