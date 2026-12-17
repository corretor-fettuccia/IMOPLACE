/* Lista e filtros sobre catalogo.json. Executa no navegador e funciona com servidor HTTP local. */
'use strict';
const form=$('.search'), grid=$('#grid'), resultCount=$('.list-head span');
const advanced=$('#rf'), toggle=$('#tg'), counter=$('#cnt'), sorter=$('#sort-order');
const perPage=$('#page-size'), pagination=$('#pagination'), pageButtons=$('#page-buttons'), pageSummary=$('#page-summary');
const tabs=$$('.tabs button');
let entries=[], filtered=[], page=1, tab='comprar';
const selected = group => $('.chip[aria-pressed="true"]',group)?.textContent.trim() || null;
const selectedMany = group => $$('.chip[aria-pressed="true"]',group).map(c=>c.textContent.trim());
const groupByTitle = title => $$('.grp',advanced).find(g=>clean($('h3',g)?.textContent)===clean(title));
const amount = value => {
  const input=String(value || '').trim();
  if (!input) return null;
  const cleaned=input.replace(/[^\d.,]/g,'').replace(/\./g,'').replace(',','.');
  const n=Number(cleaned);return Number.isFinite(n)?n:null;
};
const minChoice = group => Number.parseInt(selected(group),10) || 0;
function updateCount() {
  const activeChips=$$('.chip[aria-pressed="true"]',advanced).length;
  const activeRanges=$$('input',advanced).filter(el=>el.value.trim()).length;
  counter.textContent=(activeChips+activeRanges)||'';
}
function setTab(which) {
  tab=which;
  tabs.forEach(btn=>btn.setAttribute('aria-selected',String(btn.dataset.tab===which)));
  apply();
}
/* Código do imóvel: só os dígitos; localiza pelo início do código e ignora os demais filtros e a aba. */
const codigoBusca = () => String($('#cod')?.value ?? '').replace(/\D/g,'');
const codigoDe = item => String(item.id ?? '').replace(/\D/g,'') || (String(item.codigo ?? '').match(/(\d+)$/)||[])[1] || '';
function matches(item) {
  const cod=codigoBusca();
  if (cod) return codigoDe(item).startsWith(cod);
  if (tab==='lancamento' && item.categoria!=='lancamento') return false;
  const search=clean($('#q').value.trim());
  if (search && !clean([item.titulo,item.tipo,item.descricao,local(item)].join(' ')).includes(search)) return false;
  if ($('#t').value!=='Todos' && item.tipo!==$('#t').value) return false;
  if ($('#p').value && $('#p').value!=='Sem limite' && Number(item.preco)>Number($('#p').value)) return false;
  if ($('#a').value && $('#a').value!=='Qualquer' && !((areaCard(item)||0)>=Number($('#a').value))) return false;
  if (Number(item.dormitorios||0)<minChoice(groupByTitle('Dormitórios'))) return false;
  if (Number(item.banheiros||0)<minChoice(groupByTitle('Banheiros'))) return false;
  if (Number(item.vagas||0)<minChoice(groupByTitle('Vagas de garagem'))) return false;
  const condition=selected(groupByTitle('Condição'));
  if (condition && clean(item.condicao)!==clean(condition)) return false;
  const money=$$('input',groupByTitle('Faixa de preço (R$)')).map(e=>amount(e.value));
  const area=$$('input',groupByTitle('Área (m²)')).map(e=>amount(e.value));
  if (money[0]!==null && Number(item.preco)<money[0]) return false;
  if (money[1]!==null && Number(item.preco)>money[1]) return false;
  if (area[0]!==null && Number(item.areaTotal)<area[0]) return false;
  if (area[1]!==null && Number(item.areaTotal)>area[1]) return false;
  const conditions=selectedMany(groupByTitle('Condições de compra'));
  if (conditions.includes('Aceita financiamento') && !item.financiamento) return false;
  if (conditions.includes('Aceita permuta') && !item.permuta) return false;
  if (conditions.includes('Documentação em dia') && !item.documentacaoEmDia) return false;
  const wanted=selectedMany(groupByTitle('Comodidades'));
  if (!wanted.every(x=>(item.comodidades||[]).some(y=>clean(x)===clean(y)))) return false;
  return true;
}
function order(items) {
  const order=sorter.value;
  if (order==='Menor preço') items.sort((a,b)=>(a.preco||0)-(b.preco||0));
  else if (order==='Maior preço') items.sort((a,b)=>(b.preco||0)-(a.preco||0));
  else if (order==='Mais recentes') items.sort((a,b)=>String(b.atualizadoEm).localeCompare(String(a.atualizadoEm)));
  else items.sort((a,b)=>Number(b.destaque)-Number(a.destaque));
  /* Indisponível e vendido vão para o fim da lista (sort estável mantém a ordem escolhida). */
  const pos={in_stock:0,out_of_stock:1,sold:2};
  items.sort((a,b)=>pos[disponibilidade(a)]-pos[disponibilidade(b)]);
  return items;
}
function render() {
  const tamanho=Number(perPage.value)||12;
  const total=filtered.length;
  const totalPaginas=Math.max(1,Math.ceil(total/tamanho));
  page=Math.min(Math.max(page,1),totalPaginas);
  const inicio=(page-1)*tamanho;
  const fim=Math.min(inicio+tamanho,total);
  grid.innerHTML=total ? filtered.slice(inicio,fim).map(cardHTML).join('') : (codigoBusca() ? `<p class="empty-state">Nenhum imóvel com o código ${esc(codigoBusca())}. Confira o número.</p>` : '<p class="empty-state">Nenhum imóvel corresponde aos filtros. Experimente reduzir os critérios.</p>');
  bindCards(grid);
  resultCount.textContent=`${total} ${total===1?'encontrado':'encontrados'}`;
  pagination.hidden=!total;
  if (!total) {pageButtons.innerHTML='';pageSummary.textContent='Nenhum imóvel encontrado';return;}
  pageSummary.textContent=`Exibindo ${inicio+1} a ${fim} de ${total} imóveis — página ${page} de ${totalPaginas}`;
  const numeros=new Set([1,totalPaginas,page-1,page,page+1].filter(n=>n>=1&&n<=totalPaginas));
  const ordenados=[...numeros].sort((a,b)=>a-b);
  const controles=[`<button type="button" class="btn btn-line" data-page="${page-1}" ${page===1?'disabled':''}>Anterior</button>`];
  let ultimo=0;
  for (const numero of ordenados) {
    if (numero-ultimo>1) controles.push('<span class="page-ellipsis" aria-hidden="true">…</span>');
    controles.push(`<button type="button" class="btn btn-line page-number" data-page="${numero}" ${numero===page?'aria-current="page"':''} aria-label="Página ${numero}">${numero}</button>`);
    ultimo=numero;
  }
  controles.push(`<button type="button" class="btn btn-line" data-page="${page+1}" ${page===totalPaginas?'disabled':''}>Próximo</button>`);
  pageButtons.innerHTML=controles.join('');
}
function apply() {filtered=order(entries.filter(matches));page=1;render();updateCount();}
form.addEventListener('submit',e=>{e.preventDefault();apply();$('#imoveis').scrollIntoView({behavior:'smooth',block:'start'});});
$('#q').addEventListener('input',apply);
$('#cod').addEventListener('input',apply);
['t','p','a'].forEach(id=>$('#'+id).addEventListener('change',apply));
sorter.addEventListener('change',apply);
perPage.addEventListener('change',()=>{page=1;render();});
pageButtons.addEventListener('click',e=>{
  const button=e.target.closest('button[data-page]');
  if (!button || button.disabled)return;
  const destino=Number(button.dataset.page);
  if (!Number.isInteger(destino)||destino<1||destino>Math.ceil(filtered.length/(Number(perPage.value)||12)))return;
  page=destino;
  render();
  $('#imoveis').scrollIntoView({behavior:'smooth',block:'start'});
});
toggle.addEventListener('click',()=>{const on=advanced.classList.toggle('open');toggle.setAttribute('aria-expanded',String(on));toggle.closest('.search')?.classList.toggle('aberta',on);});
/* 5.3.1: no celular os filtros básicos ficam em Refinar; se já vierem preenchidos (link com filtro), abre a busca. */
if(['#cod','#t','#p','#a'].some(id=>{const el=$(id);return el&&el.value&&el.value!=='Todos';}))toggle.closest('.search')?.classList.add('aberta');
advanced.addEventListener('click',e=>{
  const chip=e.target.closest('.chip');if(!chip) return;
  const on=chip.getAttribute('aria-pressed')!=='true';
  if (chip.parentElement.hasAttribute('data-one')) $$('.chip',chip.parentElement).forEach(c=>c.setAttribute('aria-pressed','false'));
  chip.setAttribute('aria-pressed',String(on));apply();
});
$$('input',advanced).forEach(input=>input.addEventListener('input',apply));
$('#clr').addEventListener('click',()=>{$$('.chip',advanced).forEach(c=>c.setAttribute('aria-pressed','false'));$$('input',advanced).forEach(e=>e.value='');apply();});
tabs.forEach(btn=>btn.addEventListener('click',()=>setTab(btn.dataset.tab)));
$('#nav-lancamentos')?.addEventListener('click',()=>{});
const params=new URLSearchParams(location.search);
if (params.get('categoria')==='lancamento') tab='lancamento';
if (params.get('codigo')) $('#cod').value=params.get('codigo').replace(/\D/g,'');
tabs.forEach(btn=>btn.setAttribute('aria-selected',String(btn.dataset.tab===tab)));
/* 5.3.0: a home já vem com os destaques no HTML (SEO); só mostra "Carregando" se o grid estiver vazio. */
if (!grid.querySelector('.card')) grid.innerHTML='<p class="empty-state">Carregando imóveis...</p>';
getCatalog().then(items=>{entries=items;apply();}).catch(error=>{
  console.error('Falha no catálogo',error);
  grid.innerHTML='<p class="empty-state">Não foi possível carregar o catálogo. Abra o projeto pelo servidor HTTP local, não diretamente pelo arquivo.</p>';
  resultCount.textContent='Catálogo indisponível';
  pagination.hidden=true;
});
