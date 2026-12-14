'use strict';
// 5.2.0: narração do segundo slide (coluna, gravação, reabertura, saída pública) e ajuda de formatação da descrição.
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const root=path.resolve(__dirname,'../../..');const dir=path.join(root,'CORE');
const ler=n=>fs.readFileSync(path.join(dir,n),'utf8');
const c={console,Date};vm.createContext(c);vm.runInContext(ler('Esquema.gs')+'\n'+ler('Midias.gs'),c);
const E=c.ESQUEMA;
// Coluna nova no fim de IMOVEIS (a planilha ganha a coluna sozinha); notícias não mudam.
assert.equal(E.abas.IMOVEIS[E.abas.IMOVEIS.length-1],'VIDEO_NARRACAO_2');
assert(!E.abas.NOTICIAS.includes('VIDEO_NARRACAO_2'),'notícias fora do escopo');
assert(E.editaveis.includes('VIDEO_NARRACAO_2'));
assert(!E.texto.IMOVEIS.includes('VIDEO_NARRACAO_2'),'coluna comum: o apóstrofo protege "+ R$ 10 mil" de virar fórmula');
// Texto livre: sem o corte de 200 caracteres dos campos curtos.
const longo='Entrada facilitada, parcelas a partir de R$ 1.500. '.repeat(60);
assert(longo.length>2000);
assert.equal(c.textoNarracao_('  linha 1\r\nlinha 2  '),'linha 1\nlinha 2');
assert.equal(c.textoNarracao_(longo),longo.trim(),'texto longo inteiro');
assert.equal(c.textoNarracao_(null),'');
// Saída pública: só com o vídeo marcado e o texto preenchido (entra na assinatura: editar republica o imóvel).
const base={ID:'7',CATEGORIA:'venda',TITULO:'Casa',VIDEO_GERAR:'SIM',VIDEO_QUANDO:'agora'};
let pub=c.serializarPublico_(Object.assign({VIDEO_NARRACAO_2:'Entrada de R$ 20 mil.'},base),[],'');
assert.deepEqual(JSON.parse(JSON.stringify(pub.video)),{gerar:true,quando:'agora',agendadoEm:'',narracao2:'Entrada de R$ 20 mil.'});
pub=c.serializarPublico_(Object.assign({},base),[],'');
assert.deepEqual(JSON.parse(JSON.stringify(pub.video)),{gerar:true,quando:'agora',agendadoEm:''},'vazio = comportamento atual');
pub=c.serializarPublico_(Object.assign({},base,{VIDEO_GERAR:'NAO',VIDEO_NARRACAO_2:'Texto'}),[],'');
assert.deepEqual(JSON.parse(JSON.stringify(pub.video)),{gerar:false,quando:'',agendadoEm:''},'sem vídeo = sem narração');
// Salvar e reabrir pelo Apps Script (planilha simulada).
const linha={_linha:2,ID:'7',CATEGORIA:'venda',TIPO:'Casa',TITULO:'Casa',STATUS:'rascunho',ATUALIZADO_EM:'t0',VERSAO:1};
const gravadas=[];
const ims={console,Date};
vm.createContext(ims);vm.runInContext(ler('Esquema.gs')+'\n'+ler('Midias.gs')+'\n'+ler('Imoveis.gs'),ims);
Object.assign(ims,{exigirAdmin_:()=>'owner@example.org',comTrava_:fn=>fn(),agoraIso_:()=>'t1',
  carregar_:()=>({imoveis:{cabecalho:E.abas.IMOVEIS,linhas:[linha]},imagens:{linhas:[]},fila:{linhas:[]}}),
  textoCelula_:v=>String(v||''),gravarLinha_:(n,d,o)=>gravadas.push(Object.assign({},o)),registrarLog_:()=>{},
  solicitarPublicacaoAutomatica_:()=>{},grupoExiste_:()=>true,enfileirar_:()=>{},
  CONFIG:{siteUrl:'https://imoplace.com.br'},codigoImovel_:()=>'casa-7',caminhoImovel_:()=>'imoveis/casa-7/',
  imagensDoImovel_:()=>[]});
let r=ims.salvarImovel('7',{VIDEO_GERAR:'SIM',VIDEO_QUANDO:'agora',VIDEO_NARRACAO_2:'  '+longo+'\r\n'},'t0');
assert.equal(gravadas[0].VIDEO_NARRACAO_2,longo.trim(),'grava o texto inteiro');
assert.equal(r.VIDEO_NARRACAO_2,longo.trim(),'a tela reabre com o texto salvo');
const reaberto=ims.obterImovel('7');assert.equal(reaberto.VIDEO_NARRACAO_2,longo.trim());
const novo={_linha:3,ID:'8',TITULO:'Sem narração',ATUALIZADO_EM:'t0'};
assert.equal(ims.visaoPainel_({imagens:{linhas:[]}},novo).VIDEO_NARRACAO_2,'','cadastro antigo abre com o campo vazio');
// Planilha: texto começando com +, - ou = não vira fórmula.
const pl={console,Date};vm.createContext(pl);vm.runInContext(ler('Esquema.gs')+'\n'+ler('Planilha.gs'),pl);
assert.equal(pl.valorCelula_('VIDEO_NARRACAO_2','+ R$ 10 mil de entrada'),"'+ R$ 10 mil de entrada");
// Painel: campo na seção de vídeo, visível só com "Gerar vídeo" marcado; ajuda ⓘ ao lado de Descrição.
const js=ler('PainelJs.html');
assert(/\['VIDEO_NARRACAO_2','Narração do segundo slide \(opcional\)','area'/.test(js));
assert(js.includes("VIDEO_NARRACAO_2.closest('.campo').hidden = !gerar"));
assert(js.includes("['DESCRICAO','Descrição','area',{largo:1, ajuda:'formatacao'}]"));
['## Detalhes do imóvel','- Sacada com churrasqueira','**Área construída**','Subtítulo','Item de lista','Negrito','Novo parágrafo']
  .forEach(t=>assert(js.includes(t),t));
const css=ler('PainelCss.html');
assert(css.includes('.ajuda.aberta .ajuda-caixa{display:block}')&&css.includes('@media (hover:hover)'),'mouse e toque');
console.log('CORE 5.2.0: narração do 2º slide (grava, reabre, publica) e ajuda de formatação ok.');
