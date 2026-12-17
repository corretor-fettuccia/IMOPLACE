"""5.5.0: meta-produtos.xml no formato de imóveis da Meta (home listings)."""
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import gerador

CONF = {'urlPublica': 'https://imoplace.com.br', 'nome': 'Imoplace'}


def imovel(raiz, id_='7', meta=True, lat=-29.92, lng=-51.18, **extra):
    pasta = raiz / 'imoveis' / f'casa-{id_}' / 'imagens'; pasta.mkdir(parents=True, exist_ok=True)
    Image.new('RGB', (1600, 1200), (int(id_) % 255, 90, 60)).save(pasta / 'a.v1.webp', 'WEBP')
    e = {'id': id_, 'codigo': f'casa-{id_}', 'titulo': 'Casa com pátio | Centro, Canoas', 'tipo': 'Casa', 'categoria': 'venda',
         'descricao': '## Detalhes\n- Pátio amplo', 'preco': 425531.91, 'dormitorios': 3.0, 'banheiros': 2.0,
         'feeds': {'meta': meta, 'disponibilidade': 'in_stock'},
         'localizacao': {'bairro': 'Centro', 'cidade': 'Canoas', 'uf': 'RS', 'endereco': 'Rua A, 10', 'lat': lat, 'lng': lng, 'cep': ''},
         'imagens': [{'arquivo': f'imoveis/casa-{id_}/imagens/a.v1.webp'}]}
    e.update(extra); return e


class Meta550(unittest.TestCase):
    def test_formato_de_imoveis(self):
        with tempfile.TemporaryDirectory() as d:
            site = Path(d)
            ents = [imovel(site), imovel(site, '8', meta=False), imovel(site, '9', lat=None),
                    imovel(site, '10', tipo='Terreno', categoria='lancamento', feeds={'meta': True, 'disponibilidade': 'sold'})]
            ents[3]['localizacao']['cep'] = '92010000'
            with patch.object(gerador, 'aviso') as av:
                gerador.gravar_feed_meta(ents, site, CONF)
            raiz = ET.parse(site / 'meta-produtos.xml').getroot()
            self.assertEqual(raiz.tag, 'listings')
            ls = {x.findtext('home_listing_id'): x for x in raiz.findall('listing')}
            self.assertEqual(sorted(ls), ['10', '7'])                       # 8 não marcado; 9 sem latitude
            self.assertIn('9', av.call_args_list[0].args[0]); self.assertIn('latitude', av.call_args_list[0].args[0])
            c = ls['7']
            self.assertEqual(c.findtext('availability'), 'for_sale')
            self.assertEqual(c.findtext('price'), '425532 BRL')
            self.assertEqual(c.findtext('property_type'), 'house')
            self.assertEqual(c.findtext('listing_type'), 'for_sale_by_agent')
            self.assertEqual(c.findtext('num_beds'), '3'); self.assertEqual(c.findtext('num_baths'), '2')
            self.assertEqual(c.findtext('url'), 'https://imoplace.com.br/imoveis/casa-7/')
            self.assertEqual(c.findtext('description'), 'Detalhes Pátio amplo')
            comp = {x.get('name'): x.text for x in c.find('address')}
            self.assertEqual(comp, {'addr1': 'Rua A, 10', 'city': 'Canoas', 'region': 'RS', 'country': 'BR'})
            url = c.find('image').findtext('url')
            self.assertTrue(url.startswith('https://imoplace.com.br/meta-fotos/') and url.endswith('.jpg'))
            jpg = site / url.split('imoplace.com.br/')[1]
            with Image.open(jpg) as im:
                self.assertEqual((im.format, im.width), ('JPEG', 1080))
            t = ls['10']
            self.assertEqual(t.findtext('availability'), 'recently_sold')
            self.assertEqual((t.findtext('property_type'), t.findtext('listing_type')), ('land', 'new_construction'))
            self.assertIsNone(t.find('num_beds'))                           # terreno sem cômodos
            self.assertEqual({x.get('name'): x.text for x in t.find('address')}['postal_code'], '92010000')
            # foto fora do feed é apagada; a que continua não é refeita
            ents[0]['feeds']['meta'] = False
            with patch.object(gerador, 'aviso'):
                gerador.gravar_feed_meta(ents, site, CONF)
            self.assertFalse(jpg.exists())

    def test_google_continua_igual(self):
        with tempfile.TemporaryDirectory() as d:
            site = Path(d); e = imovel(site); e['feeds']['google'] = True
            with patch.object(gerador, 'aviso'):
                gerador.gravar_feeds([e], site, CONF)
            xml = (site / 'merchant-produtos.xml').read_text()
            self.assertIn('<rss version="2.0"', xml); self.assertIn('<g:id>7</g:id>', xml)


if __name__ == '__main__':
    unittest.main()
