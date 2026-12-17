"""5.4.0: versões leves das fotos antigas, limpeza de variantes sem uso, cards e subtítulos."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import gerador
import imagens_adaptativas as adaptive
import localidades
import paginas


def foto_legada(raiz, largura=1600, altura=1200):
    pasta = raiz / 'imoveis' / 'casa-7' / 'imagens'
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / 'a.v1.webp'
    Image.new('RGB', (largura, altura), (120, 90, 60)).save(arquivo, 'WEBP')
    return 'imoveis/casa-7/imagens/a.v1.webp'


class Imagens540(unittest.TestCase):
    def test_foto_antiga_ganha_480_e_960_sem_mexer_no_original(self):
        with tempfile.TemporaryDirectory() as d:
            site = Path(d); rel = foto_legada(site); antes = (site / rel).read_bytes()
            item = {'id': '7', 'codigo': 'casa-7', 'titulo': 'Casa', 'imagens': [{'arquivo': rel, 'alt': 'Casa'}]}
            adaptive.enriquecer([item], site)
            a = item['imagens'][0]['adaptativas']
            self.assertEqual([r['largura'] for r in a['formatos']['webp']], [480, 768, 960])
            self.assertNotIn('social', a)                              # Open Graph continua com o original
            self.assertEqual((site / rel).read_bytes(), antes)
            self.assertEqual(item['imagens'][0]['arquivo'], rel)       # vídeos e Merchant: mesmo caminho
            self.assertEqual(paginas.imagem_social(item['imagens'][0]), rel)
            html = paginas.picture(item['imagens'][0], item, 1, localidades.CARD_SIZES)
            self.assertIn('480w', html); self.assertIn('768w', html); self.assertIn('960w', html); self.assertIn('a.v1.webp 1600w', html)
            self.assertIn('width="1600" height="1200"', html)
            # segunda publicação: usa o que já existe, não recria
            with patch.object(Image.Image, 'save', side_effect=AssertionError('não deveria recriar')):
                adaptive.enriquecer([item], site)

    def test_lote_por_execucao(self):
        with tempfile.TemporaryDirectory() as d:
            site = Path(d); fotos = []
            for k in range(3):
                rel = foto_legada(site).replace('a.v1', f'f{k}.v1')
                Image.new('RGB', (1600, 1200), (k * 60, 90, 60)).save(site / rel, 'WEBP'); fotos.append({'arquivo': rel})
            with patch.object(adaptive, 'LEVE_POR_EXECUCAO', 2):
                adaptive.enriquecer([{'imagens': fotos}], site)
            self.assertEqual(sum('adaptativas' in f for f in fotos), 2)   # a terceira fica para a próxima

    def test_limpeza_de_variantes_sem_uso(self):
        with tempfile.TemporaryDirectory() as d:
            site = Path(d); rel = foto_legada(site)
            item = {'id': '7', 'codigo': 'casa-7', 'titulo': 'Casa', 'imagens': [{'arquivo': rel}]}
            adaptive.enriquecer([item], site)
            velha = site / 'imoveis/casa-7/imagens/adaptativas/v322-velha'; velha.mkdir(); (velha / '480.jpg').write_bytes(b'x')
            gerador.limpar([item], site, {})
            self.assertFalse(velha.exists())
            self.assertTrue((site / item['imagens'][0]['adaptativas']['formatos']['webp'][0]['arquivo']).is_file())
            with patch.dict(os.environ, {'IMOPLACE_IMAGENS_ADAPTATIVAS': '0'}):
                item['imagens'][0].pop('adaptativas'); gerador.limpar([item], site, {})
            self.assertTrue((site / 'imoveis/casa-7/imagens/adaptativas').is_dir(), 'desligado: não apaga nada')

    def test_card_sem_traco_e_area_util(self):
        v = lambda x: str(int(x)) if isinstance(x, float) and x.is_integer() else str(x).replace('.', ',')
        e = {'tipo': 'Apartamento', 'dormitorios': 3.0, 'banheiros': None, 'vagas': 0, 'areaTotal': None, 'areaUtil': 243.0}
        self.assertEqual(localidades.especs(e, v), '<span><b>3</b> dorm.</span><span><b>0</b> vagas</span><span><b>243</b> m²</span>')
        self.assertEqual(localidades.especs({'tipo': 'Casa'}, v), '')
        self.assertEqual(localidades.area_card({'areaUtil': 54.0, 'areaTotal': 70}), 54.0)
        self.assertNotIn('—', localidades._card({'codigo': 'x-1', 'titulo': 'X', 'tipo': 'Casa', 'localizacao': {}, 'imagens': []}))

    def test_card_da_cidade_com_carrossel(self):
        e = {'codigo': 'casa-7', 'titulo': 'Casa', 'tipo': 'Casa', 'localizacao': {},
             'imagens': [{'arquivo': f'imoveis/casa-7/imagens/f{k}.webp'} for k in range(7)]}
        html = localidades._card(e)
        self.assertEqual(html.count('class="sl'), 5)                    # até 5 fotos, como na home
        self.assertEqual(html.count('<template>'), 4)                   # 2ª a 5ª só carregam no hover
        self.assertIn('class="fav"', html); self.assertIn('class="plb"', html); self.assertEqual(html.count('<i>') + html.count('<i class="on">'), 5)
        import inspect
        self.assertIn("bindCards(document.querySelector('.loc-grid'))", inspect.getsource(localidades.html))

    def test_capa_do_card_carrega_na_hora(self):
        with tempfile.TemporaryDirectory() as d:
            site = Path(d); rel = foto_legada(site)
            e = {'codigo': 'casa-7', 'titulo': 'Casa', 'tipo': 'Casa', 'localizacao': {},
                 'imagens': [{'arquivo': rel}, {'arquivo': rel}]}
            html = localidades._card(e)
            capa, resto = html.split('<template>', 1)
            self.assertIn('loading="eager"', capa); self.assertNotIn('fetchpriority', capa)
            self.assertIn('loading="lazy"', resto)
        self.assertIn('fetchpriority="high"', paginas.picture({'arquivo': rel}, e, 0))   # galeria: 1ª foto continua prioritária

    def test_botao_simule(self):
        b = paginas.botao_simule
        self.assertIn('href="#simulador"', b({'tipo': 'Apartamento'}))
        self.assertIn('>Simule<', b({'tipo': 'Casa'}))
        self.assertEqual(b({'tipo': 'Comercial'}), '')
        self.assertEqual(b({'tipo': 'Casa', 'disponibilidade': 'sold'}), '')

    def test_subtitulo_sem_espaco(self):
        self.assertEqual(paginas.descricao_html('##MEDIDAS.\nTexto'), '<h4>MEDIDAS.</h4>\n<p>Texto</p>')
        self.assertEqual(paginas.descricao_html('##Condições de pagamento##'), '<h4>Condições de pagamento</h4>')
        self.assertEqual(paginas.descricao_html('Texto ## no meio'), '<p>Texto ## no meio</p>')
        self.assertEqual(paginas.descricao_simples('##Condições##\n- Entrada'), 'Condições Entrada')

    def test_js_igual_ao_python(self):
        raiz = Path(__file__).resolve().parents[2] / 'site/assets/js'
        js = (raiz / 'imovel.js').read_text()
        ini = js.index('function descricaoHTML'); fim = js.index('\n}\n', ini) + 3
        codigo = ("const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;');" + js[js.index('const INVISIVEIS'):js.index('\n', js.index('const INVISIVEIS'))] + '\n' + js[ini:fim] +
                  "for(const t of ['##MEDIDAS.','##Condições de pagamento##','## Detalhes','Texto ## meio'])console.log(descricaoHTML(t));")
        saida = subprocess.run(['node', '-e', codigo], capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertEqual(saida, ['<h4>MEDIDAS.</h4>', '<h4>Condições de pagamento</h4>', '<h4>Detalhes</h4>', '<p>Texto ## meio</p>'])


if __name__ == '__main__':
    unittest.main()
