'use strict';
// 5.0.0: opção de vídeo no imóvel e na notícia (CORE) — colunas, normalização, saída pública e formulário.
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const root=path.resolve(__dirname,'../../..');const dir=path.join(root,'CORE');
const ler=n=>fs.readFileSync(path.join(dir,n),'utf8');
const c={console,Date};vm.createContext(c);vm.runInContext(ler('Esquema.gs')+'\n'+ler('Midias.gs'),c);
const E=c.ESQUEMA,V=['VIDEO_GERAR','VIDEO_QUANDO','VIDEO_AGENDADO_EM'];
assert.deepEqual(Array.from(E.abas.IMOVEIS.slice(-4,-1)),V,'colunas de vídeo no fim de IMOVEIS (5.2.0: seguidas da narração do 2º slide)');
assert.deepEqual(Array.from(E.abas.NOTICIAS.slice(-3)),V,'colunas de vídeo no fim de NOTICIAS');
V.forEach(k=>assert(E.editaveis.includes(k),k));
assert(E.booleanos.includes('VIDEO_GERAR'));assert(E.texto.IMOVEIS.includes('VIDEO_AGENDADO_EM'));
// Normalização
assert.deepEqual(JSON.parse(JSON.stringify(c.normalizarVideo_({VIDEO_GERAR:'SIM',VIDEO_QUANDO:'agendado',VIDEO_AGENDADO_EM:'2026-12-08T10:30'},{}))),
  {VIDEO_GERAR:'SIM',VIDEO_QUANDO:'agendado',VIDEO_AGENDADO_EM:'2026-12-08T10:30'});
assert.throws(()=>c.normalizarVideo_({VIDEO_GERAR:'SIM',VIDEO_QUANDO:'agendado',VIDEO_AGENDADO_EM:''},{}),/data e a hora/);
assert.equal(c.normalizarVideo_({VIDEO_GERAR:'SIM',VIDEO_QUANDO:'agora',VIDEO_AGENDADO_EM:'2026-12-08T10:30'},{}).VIDEO_AGENDADO_EM,'','agora limpa a data');
assert.equal(c.normalizarVideo_({VIDEO_GERAR:'NAO',VIDEO_QUANDO:'xx'},{}).VIDEO_QUANDO,'agora');
assert.equal(c.dataHoraVideo_('2026-12-08 07:05:00'),'2026-12-08T07:05');
// Saída pública (entra na assinatura: mudar o vídeo republica o imóvel)
let pub=c.serializarPublico_({ID:'7',CATEGORIA:'venda',TITULO:'Casa',VIDEO_GERAR:'SIM',VIDEO_QUANDO:'agendado',VIDEO_AGENDADO_EM:'2026-12-08T10:30'},[],'');
assert.deepEqual(JSON.parse(JSON.stringify(pub.video)),{gerar:true,quando:'agendado',agendadoEm:'2026-12-08T10:30'});
pub=c.serializarPublico_({ID:'8',CATEGORIA:'venda',TITULO:'Casa'},[],'');
assert.deepEqual(JSON.parse(JSON.stringify(pub.video)),{gerar:false,quando:'',agendadoEm:''},'sem coluna = sem vídeo');
// Notícia: grava as colunas e exige capa para o vídeo
const news={console,Date,exigirAdmin_:()=>'owner@example.org',comTrava_:fn=>fn(),lerAba_:()=>({linhas:[]}),agoraIso_:()=>'2026-12-07T22:00:00Z',
  Utilities:{getUuid:()=>'12345678-abcd-1234-abcd-1234567890ab'},slugify_:x=>String(x).toLowerCase().replace(/ /g,'-'),
  anexarLinha_:(n,t,row)=>news.inserted=row,registrarLog_:()=>{},propriedade_:()=>'',dispararWorkflow_:()=>{}};
vm.createContext(news);vm.runInContext(ler('Esquema.gs')+'\n'+ler('Noticias.gs'),news);
news.salvarNoticia('',{TITULO:'Teste',CORPO:'Corpo',STATUS:'publicado',CAPA_URL:'https://imoplace.com.br/pictures/a.jpg',VIDEO_GERAR:'SIM',VIDEO_QUANDO:'agendado',VIDEO_AGENDADO_EM:'2026-12-09T09:00'},0);
assert.equal(news.inserted.VIDEO_GERAR,'SIM');assert.equal(news.inserted.VIDEO_QUANDO,'agendado');assert.equal(news.inserted.VIDEO_AGENDADO_EM,'2026-12-09T09:00');
assert.throws(()=>news.salvarNoticia('',{TITULO:'Sem capa',CORPO:'Corpo',STATUS:'publicado',VIDEO_GERAR:'SIM',VIDEO_QUANDO:'agora'},0),/capa/);
news.salvarNoticia('',{TITULO:'Sem vídeo',CORPO:'Corpo',STATUS:'publicado'},0);assert.equal(news.inserted.VIDEO_GERAR,'NAO');
// Painel: botão das fotos ao lado de Salvar; seção de vídeo no imóvel e na notícia
const painel=ler('Painel.html');
const acoes=painel.slice(painel.indexOf('class="editor-acoes"'),painel.indexOf('</div>',painel.indexOf('class="editor-acoes"')));
assert(acoes.includes('id="btn-salvar-fotos"')&&acoes.indexOf('btn-salvar-fotos')<acoes.indexOf('id="btn-salvar"'),'botão das fotos ao lado de Salvar');
assert.equal((painel.match(/id="btn-salvar-fotos"/g)||[]).length,1);
const js=ler('PainelJs.html');assert(js.includes("'VIDEO_GERAR'")&&js.includes("'datahora'")&&js.includes('videoQuando'));
assert(ler('NoticiasJs.html').includes('name="VIDEO_AGENDADO_EM"'));
console.log('CORE 5.0.0: vídeo no imóvel e na notícia, agendamento e botão das fotos ok.');
