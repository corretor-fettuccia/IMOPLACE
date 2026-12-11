'use strict';
/* 5.1.0: cadastro de cidades e bairros no CORE (abas, slug fixo, renomear, conferência) e lista de notícias por data. */
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const dir=path.join(path.resolve(__dirname,'../../..'),'CORE');
const ler=n=>fs.readFileSync(path.join(dir,n),'utf8');
if(!fs.existsSync(path.join(dir,'Localidades.gs'))){console.log('CORE anterior à 5.1.0: teste de cidades e bairros ignorado.');process.exit(0);}
function contexto(cidades,bairros,imoveis){
  const logs=[],marcadas=[],gravadas=[],apagadas=[],disparos=[];
  const tab={CIDADES:{cabecalho:[],linhas:cidades},BAIRROS:{cabecalho:[],linhas:bairros},IMOVEIS:{cabecalho:[],linhas:imoveis}};
  const ctx={imoveis:tab.IMOVEIS,imagens:{linhas:[]},fila:{linhas:[]}};
  const c={console,Date,JSON,Math,String,RegExp,
    exigirAdmin_:()=>'admin@x',comTrava_:fn=>fn(),carregar_:()=>ctx,CONFIG:{siteUrl:'https://imoplace.com.br'},
    noSite_:im=>String(im.NO_SITE).toUpperCase()==='SIM',agoraIso_:()=>'2026-12-11T12:00:00.000Z',
    lerAba_:n=>tab[n],
    anexarLinha_:(n,d,o)=>{o._linha=d.linhas.length+2;d.linhas.push(o);return o;},
    gravarLinha_:(n,d,o)=>gravadas.push([n,o.ID]),apagarLinhas_:(n,l)=>apagadas.push([n,l]),
    registrarLog_:(...a)=>logs.push(a),
    marcarAlteracao_:(cx,im,motivo)=>{marcadas.push([im.ID,motivo]);im.ESTADO_SYNC='pendente';},
    solicitarPublicacaoAutomatica_:r=>disparos.push(r)};
  vm.createContext(c);vm.runInContext(ler('Esquema.gs')+'\n'+ler('Midias.gs')+'\n'+ler('Localidades.gs'),c);
  return {c,logs,marcadas,gravadas,apagadas,disparos,tab};
}
// Esquema: abas novas e regras puras.
let t=contexto([],[],[]);const E=t.c.ESQUEMA;
assert.deepEqual(Array.from(E.abas.CIDADES),['ID','NOME','UF','SLUG','TEXTO','CRIADO_EM','ATUALIZADO_EM']);
assert.deepEqual(Array.from(E.abas.BAIRROS),['ID','CIDADE_ID','NOME','SLUG','TEXTO','GERAR_PAGINA','CRIADO_EM','ATUALIZADO_EM']);
assert.equal(t.c.chaveLocal_('  Estância   VELHA '),'estancia velha');
assert.equal(t.c.slugLocal_("Mont'Serrat"),'mont-serrat');
assert.equal(t.c.slugUnico_('centro',['centro','centro-2']),'centro-3');
assert.equal(t.c.proximoIdLocal_([{ID:'B9'},{ID:'B2'},{ID:'C40'}],'B'),'B10');
assert.equal(t.c.sugestaoNome_('NOSSA SENHORA DAS GRAÇAS'),'Nossa Senhora das Graças');
assert.throws(()=>t.c.normalizarCidade_({NOME:'Canoas',UF:'R'}),/UF/);
assert.equal(t.c.normalizarBairro_({CIDADE_ID:'C1',NOME:'Centro'}).GERAR_PAGINA,'SIM');
assert.equal(t.c.normalizarBairro_({CIDADE_ID:'C1',NOME:'Centro',GERAR_PAGINA:'NAO'}).GERAR_PAGINA,'NAO');
// Cadastro: IDs C1/B1, slug criado uma vez e único; duplicado (sem acento/maiúsculas) recusado.
const cidades=[],bairros=[];
const imoveis=[{ID:'1',CIDADE:'CANOAS',UF:'RS',BAIRRO:'Mato grande',STATUS:'publicado',NO_SITE:'SIM'},
  {ID:'2',CIDADE:'Canoas',UF:'RS',BAIRRO:'Mato Grande',STATUS:'rascunho',NO_SITE:'NAO'},
  {ID:'3',CIDADE:'Canoas',UF:'RS',BAIRRO:'Fátima',STATUS:'publicado',NO_SITE:'SIM'},
  {ID:'4',CIDADE:'Porto Alegre',UF:'RS',BAIRRO:'Centro',STATUS:'publicado',NO_SITE:'SIM'}];
t=contexto(cidades,bairros,imoveis);
const c1=t.c.salvarCidade('',{NOME:'Canoas',UF:'rs',TEXTO:'Texto'});
assert.equal(c1.ID,'C1');assert.equal(c1.SLUG,'canoas');assert.equal(c1.UF,'RS');
assert.equal(c1.FILA,1);                                                 // cidade nova com imóvel no site: 1 na fila basta
assert.throws(()=>t.c.salvarCidade('',{NOME:'canoas',UF:'RS'}),/Já existe/);
const b1=t.c.salvarBairro('',{CIDADE_ID:'C1',NOME:'Mato Grande'});
assert.equal(b1.ID,'B1');assert.equal(b1.SLUG,'mato-grande');
assert.throws(()=>t.c.salvarBairro('',{CIDADE_ID:'C1',NOME:'MATO GRANDE'}),/Já existe/);
assert.throws(()=>t.c.salvarBairro('',{CIDADE_ID:'C9',NOME:'X'}),/não encontrada/);
// Renomear o bairro: o slug fica; os imóveis dele (qualquer grafia) recebem o nome novo; os do site entram na fila.
t.marcadas.length=0;
const b1e=t.c.salvarBairro('B1',{CIDADE_ID:'C1',NOME:'Mato Grande Novo',TEXTO:''});
assert.equal(b1e.SLUG,'mato-grande');assert.equal(bairros[0].SLUG,'mato-grande');
assert.equal(imoveis[0].BAIRRO,'Mato Grande Novo');assert.equal(imoveis[1].BAIRRO,'Mato Grande Novo');
assert.deepEqual(t.marcadas,[['1','bairro']]);
assert.throws(()=>t.c.salvarBairro('B1',{CIDADE_ID:'C2',NOME:'X'}),/trocar a cidade|não encontrada/);
// Só o texto mudou: basta 1 imóvel na fila para o site refazer as páginas.
t.marcadas.length=0;
t.c.salvarBairro('B1',{CIDADE_ID:'C1',NOME:'Mato Grande Novo',TEXTO:'Bairro tranquilo.'});
assert.equal(t.marcadas.length,1);
// Exclusão: bairro com imóvel e cidade com bairro são recusados.
assert.throws(()=>t.c.excluirBairro('B1'),/ainda tem/);
assert.throws(()=>t.c.excluirCidade('C1'),/bairros/);
// Conferência: grafias diferentes aparecem como "ajustar"; sem cadastro como "sem-cadastro".
const conf=t.c.conferirLocalidades();
const por=k=>conf.find(x=>x.CIDADE+'|'+x.BAIRRO===k);
assert.equal(por('Canoas|Fátima').SITUACAO,'sem-cadastro');assert.equal(por('Canoas|Fátima').SUGESTAO_BAIRRO,'Fátima');
assert.equal(por('CANOAS|Mato Grande Novo').SITUACAO,'ajustar');assert.equal(por('CANOAS|Mato Grande Novo').CIDADE_ID,'C1');
assert.equal(por('Porto Alegre|Centro').SITUACAO,'sem-cadastro');assert.equal(por('Porto Alegre|Centro').CIDADE_ID,'');
assert.equal(conf[conf.length-1].SITUACAO,'ok');
// Aplicar: só as linhas pedidas; o nome do cadastro vai para os imóveis; os do site entram na fila.
t.marcadas.length=0;
const r=t.c.aplicarLocalidades([{CIDADE:'CANOAS',UF:'RS',BAIRRO:'Mato Grande Novo',CIDADE_ID:'C1',BAIRRO_ID:'B1'}]);
assert.equal(r.ALTERADOS,1);assert.equal(imoveis[0].CIDADE,'Canoas');assert.deepEqual(t.marcadas,[['1','localidade']]);
assert.throws(()=>t.c.aplicarLocalidades([{CIDADE:'X',UF:'RS',BAIRRO:'',CIDADE_ID:''}]),/Escolha a cidade/);
// Renomear a cidade leva o nome novo a todos os imóveis dela.
t.c.salvarCidade('C1',{NOME:'Canoas RS',UF:'RS',TEXTO:'Texto'});
assert(imoveis.filter(i=>i.ID!=='4').every(i=>i.CIDADE==='Canoas RS'));assert.equal(cidades[0].SLUG,'canoas');
// Painel: formulário usa o cadastro; botão "Bairros"; Notícias por data.
const pj=ler('PainelJs.html');
assert(pj.includes("['CIDADE','Cidade','cidade'],['BAIRRO','Bairro','bairro']"));
assert(pj.includes("api('listarLocalidades')")&&pj.includes("api('aplicarLocalidades'")&&pj.includes("api('conferirLocalidades')"));
assert(ler('Painel.html').includes('id="btn-locais"'));
assert(ler('Imoveis.gs').includes('localidades: localidadesParaFormulario_()'));
const nj=ler('NoticiasJs.html');
assert(nj.includes('noticiasEstado.itens.sort((a,b)=>noticiaQuando(b)-noticiaQuando(a))'));
const nctx={dataBR:iso=>iso?iso.slice(0,10):'—',esc:x=>String(x)};vm.createContext(nctx);
vm.runInContext(nj.slice(nj.indexOf('function noticiaQuando'),nj.indexOf('async function carregarNoticias')),nctx);
const lista=[{ID:'a',PUBLICADO_EM:'2026-12-01T10:00:00Z'},{ID:'b',CRIADO_EM:'2026-12-10T10:00:00Z',STATUS:'rascunho'},{ID:'c',PUBLICADO_EM:'2026-12-05T10:00:00Z'}];
assert.deepEqual(lista.sort((x,y)=>nctx.noticiaQuando(y)-nctx.noticiaQuando(x)).map(x=>x.ID),['b','c','a']);
assert.equal(nctx.noticiaDatas({STATUS:'publicado',PUBLICADO_EM:'2026-12-01T10:00:00Z',ATUALIZADO_EM:'2026-12-03T10:00:00Z'}),'Publicada em 2026-12-01 · atualizada em 2026-12-03');
console.log('CORE 5.1.0: cidades e bairros e lista de notícias aprovados.');
