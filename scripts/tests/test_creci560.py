"""5.6.0: feed-creci-org.xml no padrão do Portal CRECI."""
import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import feed_creci
import gerador

CONF = {'urlPublica': 'https://imoplace.com.br', 'nome': 'Imoplace'}
NS = '{http://tempuri.org/XMLSchema1.xsd}'


def imovel(raiz, id_='7', meta=True, disp='in_stock', loc=None, **extra):
    pasta = raiz / 'imoveis' / f'casa-{id_}' / 'imagens'; pasta.mkdir(parents=True, exist_ok=True)
    Image.new('RGB', (1600, 1200), (int(id_) % 255, 90, 60)).save(pasta / 'a.v1.webp', 'WEBP')
    return {'id': id_, 'codigo': f'casa-{id_}', 'titulo': 'Casa & pátio | Centro, Canoas', 'tipo': 'Casa', 'categoria': 'venda',
            'descricao': '## Detalhes\n- Pátio ]]> amplo', 'preco': 450000.5, 'financiamento': True, 'dormitorios': 3.0,
            'suites': 0.0, 'banheiros': 2.0, 'vagas': None, 'areaTotal': 200.0, 'areaUtil': None,
            'anunciante': {'creci': '83599F'}, 'feeds': {'meta': meta, 'disponibilidade': disp}, 'midias': [],
            'localizacao': {'bairro': 'Centro', 'cidade': 'Canoas', 'uf': 'RS', 'endereco': 'Rua A B C, 10', 'lat': None,
                            'lng': None, 'cep': '92010000', **(loc or {})},
            'imagens': [{'arquivo': f'imoveis/casa-{id_}/imagens/a.v1.webp', 'legenda': 'Frente', 'alt': 'x'}], **extra}


class Creci(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); self.site = Path(self.d.name); self.addCleanup(self.d.cleanup)

    def gerar(self, *ents):
        with patch.object(feed_creci, 'aviso') as av:
            feed_creci.gravar_feed_creci(list(ents), self.site, CONF)
        self.avisos = [c.args[0] for c in av.call_args_list]
        raiz = ET.parse(self.site / 'feed-creci-org.xml').getroot()
        for x in raiz.iter():
            x.tag = x.tag.replace(NS, '')
        return raiz

    def test_campos_e_ordem(self):
        r = self.gerar(imovel(self.site))
        self.assertEqual((r.tag, [x.tag for x in r]), ('publish', ['client_info', 'properties']))
        self.assertEqual(r.findtext('client_info/creci'), '83599-F')
        p = r.find('properties/property')
        self.assertEqual([x.tag for x in p], ['common_data', 'composition', 'photos'])
        c = p.find('common_data')
        self.assertEqual([x.tag for x in c], ['total_area', 'financing', 'obs', 'reference_code', 'master_type', 'type', 'purpose', 'address'])
        self.assertEqual((c.findtext('master_type'), c.findtext('type')), ('M-2', 'M-2-T-1'))
        self.assertEqual((c.findtext('purpose/sell_price'), c.findtext('purpose/sell_available')), ('450000.50', '1'))
        self.assertIn('Casa & pátio', c.findtext('obs')); self.assertIn('amplo', c.findtext('obs'))
        a = c.find('address')
        self.assertEqual([a.findtext(x) for x in ('show_map', 'show_address', 'type_address', 'street_address', 'number', 'zipcode')],
                         ['0', '2', 'Rua', 'A B C', '10', '92010000'])
        self.assertEqual({x.tag: x.text for x in p.find('composition')}, {'bathroom': '2', 'suite': '0', 'bedroom': '3'})
        url = p.findtext('photos/photo/big_file_url')
        self.assertTrue(url.endswith('.jpg')); self.assertTrue((self.site / url.split('.com.br/')[1]).is_file())

    def test_so_marcado_e_disponivel(self):
        r = self.gerar(imovel(self.site, '1'), imovel(self.site, '2', meta=False), imovel(self.site, '3', disp='sold'),
                       imovel(self.site, '4', disp='out_of_stock'), imovel(self.site, '5', loc={'bairro': ''}),
                       imovel(self.site, '6', loc={'cep': '', 'endereco': 'Centro, Canoas - RS'}))
        self.assertEqual([x.text for x in r.iter('reference_code')], ['1'])
        self.assertEqual(len(self.avisos), 2)
        self.assertIn('bairro', self.avisos[0]); self.assertIn('CEP', self.avisos[1])

    def test_cep(self):
        c = feed_creci.Ceps(self.site)
        def cep(**loc): return c.do_imovel({'localizacao': {'uf': 'RS', 'cidade': 'Canoas', 'bairro': 'Fátima', **loc}})
        self.assertEqual(cep(endereco='Av. do Nazário, 2100, no bairro Estância Velha'), '92035000')
        self.assertEqual(cep(endereco='Rua X Y, 5 - CEP 92.200-001'.replace('.', '')), '92200001')
        self.assertEqual(cep(cidade='Nova Santa Rita', endereco='Centro'), '92480000')
        self.assertIsNone(cep(endereco='Rua Nova Rua, 5'))   # sem rede fora da publicação
        dados = [{'cep': '92000-111', 'logradouro': 'Rua Nova Rua', 'bairro': 'Outro'}, {'cep': '92000-222', 'logradouro': 'Rua Nova Rua', 'bairro': 'Fátima'}]
        resp = type('R', (), {'read': lambda self: json.dumps(dados).encode(), '__enter__': lambda self: self, '__exit__': lambda self, *a: None})()
        with patch('urllib.request.urlopen', return_value=resp) as net, patch.dict(os.environ, {'IMOPLACE_GEOCODIFICAR': '1'}):
            self.assertEqual(cep(endereco='Rua Nova Rua, 5'), '92000222'); self.assertEqual(cep(endereco='Rua Nova Rua, 9'), '92000222')
            self.assertIsNone(cep(endereco='Rua Nova Rua, 5', bairro='Terceiro'))   # ambíguo: pede o CEP
        self.assertEqual(net.call_count, 2)
        self.assertIn('Rua%20Nova%20Rua', net.call_args.args[0].full_url)

    def test_tipos(self):
        for tipo, titulo, sub in (('Terreno', '', 'M-4-T-1'), ('Cobertura', '', 'M-1-T-3'), ('Comercial', 'Pavilhão de esquina', 'M-3-T-6'),
                                  ('Comercial', 'Sala comercial em prédio', 'M-3-T-15')):
            self.assertEqual(feed_creci.tipo_creci({'tipo': tipo, 'titulo': titulo})[1], sub)

    def test_falha_nao_derruba_os_outros(self):
        e = imovel(self.site); e['feeds']['google'] = True
        with patch.object(feed_creci, 'gravar_feed_creci', side_effect=RuntimeError('x')), patch.object(gerador, 'aviso') as av:
            gerador.gravar_feeds([e], self.site, CONF)
        self.assertTrue(av.called); self.assertIn('<g:id>7</g:id>', (self.site / 'merchant-produtos.xml').read_text())


if __name__ == '__main__':
    unittest.main()
