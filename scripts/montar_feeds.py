"""5.5.2: refaz só os feeds (Google Merchant e Meta) a partir do catalogo.json já publicado.

Usado na publicação sem fila: não lê a planilha, não mexe em imóveis, páginas, sitemap nem versões.
"""
import gerador
from comum import config, ler_json, log, site_dir


def main():
    cat = ler_json(site_dir() / 'catalogo.json')
    if not cat or not cat.get('imoveis'):
        log('feeds', 'Catálogo publicado ausente; feeds mantidos como estão')
        return
    gerador.gravar_feeds(cat['imoveis'], site_dir(), config())


if __name__ == '__main__':
    main()
