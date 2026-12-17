"""Deriva cada formato diretamente dos pixels da matriz. Nunca deriva JXL de JPEG/WebP novo."""
from formatos_imagens import formato_padrao
import hashlib
import io
import json
import os
from PIL import Image,ImageOps,features
from jxl_codec import decode as decode_jxl,encode as encode_jxl
WIDTHS=(480,768,1200,1600)

def abrir_matriz(src):
    if src.suffix.lower()=='.jxl': return decode_jxl(src)
    with Image.open(src) as original:
        if original.width*original.height>50_000_000:raise ValueError('Imagem acima de 50 megapixels')
        image=ImageOps.exif_transpose(original)
        if image.info.get('icc_profile'):
            from PIL import ImageCms
            image=ImageCms.profileToProfile(image,ImageCms.ImageCmsProfile(io.BytesIO(image.info['icc_profile'])),ImageCms.createProfile('sRGB'),outputMode='RGBA' if 'A' in image.getbands() else 'RGB')
        return image.copy()

def gerar(foto,site):
    native=bool(foto.get('matriz'));src=site/(foto.get('matriz') or foto['arquivo'])
    key='v331-'+hashlib.sha256(src.read_bytes()).hexdigest()[:16]+'-a'+str(int(os.environ.get('IMOPLACE_AVIF')=='1'))+'-j'+str(int(os.environ.get('IMOPLACE_JXL')=='1'))
    key+='-p'+formato_padrao()
    folder=src.parent/'adaptativas'/key;manifest=folder/'manifesto.json'
    if manifest.is_file():
        cached=json.loads(manifest.read_text());rows=[x for items in cached.get('formatos',{}).values() for x in items]+[cached.get('social',{})]
        if rows and all((site/row.get('arquivo','')).is_file() for row in rows):
            cached['preferido']=formato_padrao()
            return cached
    image=abrir_matriz(src)
    if image.width*image.height>50_000_000:raise ValueError('Imagem acima de 50 megapixels')
    alpha='A' in image.getbands() and image.getchannel('A').getextrema()[0]<255
    formats=[('png','PNG',None),('webp','WEBP',80)] if alpha else [('jpg','JPEG',84),('webp','WEBP',80)]
    if formato_padrao()=='png' and not alpha:formats.append(('png','PNG',None))
    if os.environ.get('IMOPLACE_AVIF')=='1' and features.check('avif'):formats.append(('avif','AVIF',55))
    widths=sorted(set(min(w,image.width) for w in WIDTHS));folder.mkdir(parents=True,exist_ok=True)
    result={'largura':image.width,'altura':image.height,'formatos':{},'versaoConteudo':key,'origem':'jxl-lossless' if src.suffix.lower()=='.jxl' else src.suffix.lower().lstrip('.')+'-matriz' if native else 'webp-legado','preferido':formato_padrao()}
    for ext,fmt,quality in formats:
        variants=[]
        for w in widths:
            im=image.resize((w,max(1,round(image.height*w/image.width))),Image.Resampling.LANCZOS)
            if not alpha:im=im.convert('RGB')
            im.info={};path=folder/f'{w}.{ext}';im.save(path,fmt,**({'quality':quality} if quality else {}))
            variants.append(dict(arquivo=path.relative_to(site).as_posix(),largura=im.width,altura=im.height,bytes=path.stat().st_size,mime=Image.MIME[fmt]))
        result['formatos'][ext]=variants
    if src.suffix.lower()=='.jxl' or os.environ.get('IMOPLACE_JXL')=='1':
        variants=[]
        for w in widths:
            im=image.resize((w,max(1,round(image.height*w/image.width))),Image.Resampling.LANCZOS)
            path=folder/f'{w}.jxl';encode_jxl(im,path)
            variants.append(dict(arquivo=path.relative_to(site).as_posix(),largura=im.width,altura=im.height,bytes=path.stat().st_size,mime='image/jxl'))
        result['formatos']={'jxl':variants,**result['formatos']}
    # JPEG social com área fixa, sem cortar a marca ou depender de suporte JXL.
    social=Image.new('RGB',(1200,630),'white');preview=image.copy();preview.thumbnail((1200,630),Image.Resampling.LANCZOS)
    if 'A' in preview.getbands():social.paste(preview,((1200-preview.width)//2,(630-preview.height)//2),preview.getchannel('A'))
    else:social.paste(preview.convert('RGB'),((1200-preview.width)//2,(630-preview.height)//2))
    path=folder/'social.jpg';social.save(path,'JPEG',quality=88)
    result['social']=dict(arquivo=path.relative_to(site).as_posix(),largura=1200,altura=630,bytes=path.stat().st_size,mime='image/jpeg')
    manifest.write_text(json.dumps(result,ensure_ascii=False,indent=2));return result

# 5.4.0: fotos antigas (WebP já publicado, sem matriz) ganham versões 480/768/960 em WebP para cards e
# celular. O arquivo original continua sendo o maior candidato do srcset, a imagem do Open Graph, do
# Merchant e a que o imoplace-videos baixa: nada disso muda.
LARGURAS_LEVES=(480,768,960)
LEVE_POR_EXECUCAO=int(os.environ.get('IMOPLACE_VARIANTES_LEVES_LIMITE','150'))

def gerar_leve(foto,site,pode_criar=True):
    """Versões 480/768/960 px em WebP de uma foto antiga. Devolve (manifesto ou None, criou agora?)."""
    src=site/foto['arquivo']
    with Image.open(src) as cabecalho:largura=cabecalho.width
    if not any(w<largura*0.85 for w in LARGURAS_LEVES):return None,False   # já pequena: fica como está
    key='l540-'+hashlib.sha256(src.read_bytes()).hexdigest()[:16]
    folder=src.parent/'adaptativas'/key;manifest=folder/'manifesto.json'
    if manifest.is_file():
        cached=json.loads(manifest.read_text())
        rows=cached.get('formatos',{}).get('webp',[])
        if rows and all((site/r['arquivo']).is_file() for r in rows):return cached,False
    if not pode_criar:return None,False
    with Image.open(src) as original:
        image=ImageOps.exif_transpose(original);image.load()
    widths=[w for w in LARGURAS_LEVES if w<image.width*0.85]
    if not widths:return None,False
    alpha='A' in image.getbands();rows=[]
    folder.mkdir(parents=True,exist_ok=True)
    for w in widths:
        im=image.resize((w,max(1,round(image.height*w/image.width))),Image.Resampling.LANCZOS)
        if not alpha:im=im.convert('RGB')
        im.info={};path=folder/f'{w}.webp';im.save(path,'WEBP',quality=80,method=6)
        rows.append(dict(arquivo=path.relative_to(site).as_posix(),largura=im.width,altura=im.height,mime='image/webp'))
    result={'largura':image.width,'altura':image.height,'formatos':{'webp':rows},'versaoConteudo':key,
            'origem':'webp-legado-leve','incluirOriginal':True,'preferido':'webp'}
    manifest.write_text(json.dumps(result,ensure_ascii=False,indent=2));return result,True

def enriquecer(entradas,site):
    criadas=0
    for item in entradas:
        for foto in item.get('imagens',[]):
            if not foto.get('matriz'):
                foto.pop('adaptativas',None)
                if os.environ.get('IMOPLACE_IMAGENS_ADAPTATIVAS')=='0':continue
                try:
                    pronta,criou=gerar_leve(foto,site,pode_criar=criadas<LEVE_POR_EXECUCAO)
                    criadas+=int(criou)
                    if pronta:foto['adaptativas']=pronta
                except Exception as exc:
                    print('[imagens] Mantida a foto original sem variantes:',foto['arquivo'],type(exc).__name__)
                continue
            if os.environ.get('IMOPLACE_IMAGENS_ADAPTATIVAS')=='0':foto.pop('adaptativas',None);continue
            try:foto['adaptativas']=gerar(foto,site)
            except Exception as exc:
                if foto.get('matriz'):raise RuntimeError('Falha ao gerar formatos compatíveis da matriz JXL: '+foto['arquivo']) from exc
                print('[imagens] Mantido fallback legado:',foto['arquivo'],type(exc).__name__)
