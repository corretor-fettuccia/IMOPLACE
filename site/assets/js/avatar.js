/* ImoPlace — avatar do cachorrinho ao lado do WhatsApp flutuante (versão em sprites).
   Duplo clique (ou dois toques) no cachorrinho: ele pula e some até fechar a aba (sessionStorage), com aviso
   "Cãozinho escondido" e botão "Mostrar". No mobile o rodapé ganha um espaço livre no fim para ele não cobrir
   os imóveis relacionados. Fica sempre no canto da página do imóvel que tem WhatsApp,
   com o botão flutuante à vista ou não (quando o botão do cartão de contato está na tela, o flutuante some e
   o cachorrinho continua). Só se esconde com o visualizador de fotos aberto e enquanto se digita no formulário.
   Ciclo (a cada 16 s): dorme → acorda → dança com pulinho → fala (balão com "pop", WhatsApp balança) → senta → deita → dorme.
   Quando a pessoa rola a página, ele acorda, pula e volta a cochilar.
   A folha de sprites (assets/img/tijolo-sprites.webp) só é baixada depois que a página termina de carregar,
   e o estilo vem neste arquivo para CSS e JS nunca ficarem fora de sincronia no cache. */
(function () {
  'use strict';
  var MSGS = [
    'Se viu alguma coisa que gostou, só clicar no WhatsApp ou cadastrar. Eu não mordo!',
    'Gostou de algum imóvel? Clica nesse negócio verde ali, ó…',
    'Quer saber de entrada e parcela? É só chamar no WhatsApp. Eu não mordo!',
    'Tá só olhando? Fica à vontade. Qualquer coisa, o WhatsApp tá aqui do lado.',
    'Se não encontrou o que está procurando, eu te ajudo também.',
    'Olha só, não uivo não… Se estiver procurando algo neste perfil, clica nesse botão verde aí!'
  ];
  // Imóvel vendido (#det.estado-vendido): frases próprias, chamando para os outros imóveis. Servem para casa, terreno etc.
  var MSGS_VENDIDO = [
    'Ó, chegou tarde! Essa belezinha já foi vendida. Mas calma, clica no botão verde que tenho mais aqui…',
    'Essa já tem dono novo! Me conta o que você procura no botão verde que eu farejo outra pra você.',
    'Piscou, vendeu! Quer ver algo parecido? Chama no WhatsApp. Eu não mordo!',
    'Gostou desse perfil? Esse já foi, mas clica no verde ali, ó, que eu te ajudo a achar outro.'
  ];
  var CHAVE_OCULTO = 'imoAvatarOculto';
  var GAP_MOBILE = 190; // px livres depois do rodapé no mobile
  var PRIMEIRA = 2000;  // ms entre o botão aparecer e o primeiro ciclo
  var CICLO = 16000;    // ms entre uma frase e a próxima (o ciclo inteiro cabe em 13 s)

  var me = document.currentScript;
  var FOLHA = new URL('../img/tijolo-sprites.webp', (me && me.src) || location.href).href;

  // Folha: quadros de 160 px (CSS) em 32 colunas × 6 linhas. [linha, quadros, duração, repete]
  var ANIM = {
    sleep: [0, 24, 2.0, true], wake: [1, 24, 1.2, false], dance: [2, 32, 1.6, false],
    talk: [3, 16, 0.8, true], idle: [4, 24, 2.0, true], lie: [5, 16, 0.9, false]
  };

  function estilo() {
    var css = '.imo-avatar{position:fixed;right:calc(max(20px,env(safe-area-inset-right)) + 56px);' +
      'bottom:calc(max(20px,calc(env(safe-area-inset-bottom) + 16px)) - 14px);z-index:29;width:160px;height:160px;' +
      'pointer-events:none;transform-origin:bottom right;font-family:var(--b,system-ui,sans-serif)}' +
      '.imo-avatar[hidden]{display:none}' +
      '.imo-spr{pointer-events:auto;cursor:pointer;touch-action:manipulation;-webkit-tap-highlight-color:transparent;width:160px;height:160px;background-image:url("' + FOLHA + '");background-size:5120px 960px;background-repeat:no-repeat}' +
      '.imo-bubble{position:absolute;right:-60px;bottom:146px;width:270px;box-sizing:border-box;background:#fff;color:#0f1d2e;' +
      'border-radius:18px;padding:13px 16px;font-size:15px;line-height:1.45;box-shadow:0 14px 30px -10px rgba(6,19,39,.35);' +
      'opacity:0;transform:translateY(8px) scale(.95);transition:opacity .3s,transform .3s}' +
      '.imo-bubble.imo-show{opacity:1;transform:none;animation:imo-pop .5s cubic-bezier(.3,1.7,.5,1)}' +
      '@keyframes imo-pop{0%{opacity:0;transform:translateY(14px) scale(.6)}100%{opacity:1;transform:none}}' +
      '.imo-avatar.imo-saindo{animation:imo-sai .45s ease-in forwards}' +
      '@keyframes imo-sai{30%{translate:0 -16px;rotate:-6deg}100%{translate:0 30px;opacity:0;scale:.6}}' +
      '.imo-toast{position:fixed;left:max(16px,env(safe-area-inset-left));bottom:max(28px,calc(env(safe-area-inset-bottom) + 24px));z-index:31;' +
      'display:flex;align-items:center;gap:10px;background:#0f1d2e;color:#fff;border-radius:12px;padding:8px 8px 8px 14px;font-size:14px;' +
      'box-shadow:0 12px 28px -10px rgba(6,19,39,.6);font-family:var(--b,system-ui,sans-serif)}' +
      '.imo-toast[hidden]{display:none}.imo-toast button{background:none;border:0;color:#ffb35c;font:inherit;font-weight:600;cursor:pointer;padding:8px 10px;min-height:40px}' +
      '.imo-avatar.imo-pulo{animation:imo-pulo .9s ease-in-out 2}' +
      '@keyframes imo-pulo{0%,100%{translate:0 0;rotate:0deg}25%{translate:0 -14px;rotate:-5deg}50%{translate:0 0;rotate:0deg}70%{translate:0 -6px;rotate:4deg}}' +
      '.zap-flutuante.zap-chamando{animation:zap-chamar .55s ease-in-out 4!important}' +
      '@keyframes zap-chamar{0%,100%{transform:scale(1) rotate(0)}30%{transform:scale(1.14) rotate(-10deg)}60%{transform:scale(1.08) rotate(9deg)}}' +
      '.imo-bubble::after{content:"";position:absolute;right:122px;bottom:-9px;border:10px solid transparent;border-top-color:#fff;border-bottom:0}' +
      '@media (max-width:820px){.imo-avatar{right:calc(max(20px,env(safe-area-inset-right)) + 52px);transform:scale(.62)}' +
      '.imo-bubble{width:340px;font-size:24px;padding:16px 20px}' +
      'body.imo-com-avatar>footer{padding-bottom:calc(' + GAP_MOBILE + 'px + env(safe-area-inset-bottom))}}';
    Object.keys(ANIM).forEach(function (k) {
      var a = ANIM[k], n = a[1];
      var fim = a[3] ? -n * 160 : -(n - 1) * 160;
      css += '@keyframes imo-' + k + '{from{background-position-x:0}to{background-position-x:' + fim + 'px}}' +
        '.imo--' + k + '{background-position-y:' + (-a[0] * 160) + 'px;animation:imo-' + k + ' ' + a[2] + 's ' +
        (a[3] ? 'steps(' + n + ') infinite' : 'steps(' + n + ',jump-none) forwards') + '}';
    });
    css += '@media (prefers-reduced-motion:reduce){.imo-spr{animation:none!important}.imo-bubble{transition:none;animation:none!important}.zap-flutuante.zap-chamando,.imo-avatar.imo-pulo{animation:none!important}}';
    var el = document.createElement('style');
    el.textContent = css;
    document.head.appendChild(el);
  }

  var root = null, spr = null, bubble = null, toast = null, timers = [], i = 0, ativo = false;
  function oculto() { try { return sessionStorage.getItem(CHAVE_OCULTO) === '1'; } catch (e) { return !!window.__imoAvatarOculto; } }
  function marcarOculto(v) {
    window.__imoAvatarOculto = v;
    try { if (v) sessionStorage.setItem(CHAVE_OCULTO, '1'); else sessionStorage.removeItem(CHAVE_OCULTO); } catch (e) {}
  }

  function montar() {
    if (root) return;
    estilo();
    root = document.createElement('div');
    root.className = 'imo-avatar';
    root.hidden = true;
    root.setAttribute('aria-hidden', 'true');
    root.innerHTML = '<div class="imo-bubble" role="status"></div><div class="imo-spr imo--sleep"></div>';
    document.body.appendChild(root);
    spr = root.querySelector('.imo-spr');
    bubble = root.querySelector('.imo-bubble');
    toast = document.createElement('div');
    toast.className = 'imo-toast';
    toast.hidden = true;
    toast.setAttribute('role', 'status');
    toast.innerHTML = '<span>Cãozinho escondido</span><button type="button">Mostrar</button>';
    document.body.appendChild(toast);
    toast.querySelector('button').addEventListener('click', function () { marcarOculto(false); toast.hidden = true; ativo = false; sincronizar(); });
    // Duplo clique no computador; dois toques seguidos no celular (nem todo navegador móvel dispara dblclick).
    var ultimoToque = 0;
    spr.addEventListener('dblclick', esconder);
    spr.addEventListener('pointerup', function (ev) {
      if (ev.pointerType === 'mouse') return;
      var agora = Date.now();
      if (agora - ultimoToque < 350) { ultimoToque = 0; esconder(ev); } else ultimoToque = agora;
    });
  }
  var timerToast = null;
  function esconder(ev) {
    if (ev && ev.preventDefault) ev.preventDefault();
    if (!ativo || oculto()) return;
    marcarOculto(true);
    ativo = false; // sincronizar() não interrompe a animação de saída
    parar();
    bubble.classList.remove('imo-show');
    root.classList.add('imo-saindo');
    setTimeout(function () { root.classList.remove('imo-saindo'); root.hidden = true; }, 450);
    toast.hidden = false;
    clearTimeout(timerToast);
    timerToast = setTimeout(function () { toast.hidden = true; }, 6000);
  }
  var dormindo = true, ultimaReacao = 0;
  function modo(m) { spr.className = 'imo-spr imo--' + m; dormindo = m === 'sleep'; }
  function pular() { root.classList.remove('imo-pulo'); void root.offsetWidth; root.classList.add('imo-pulo'); depois(function () { root.classList.remove('imo-pulo'); }, 1900); }
  function chamarZap() {
    var zap = document.querySelector('.zap-flutuante'); if (!zap) return;
    zap.classList.remove('zap-chamando'); void zap.offsetWidth; zap.classList.add('zap-chamando');
    depois(function () { zap.classList.remove('zap-chamando'); }, 2300);
  }
  function depois(fn, ms) { timers.push(setTimeout(fn, ms)); }
  function parar() { timers.forEach(clearTimeout); timers = []; }
  function ciclo() {
    // Confere a cada fala: o imovel.js pode redesenhar a página e mudar o estado do imóvel.
    var msgs = document.querySelector('#det.estado-vendido') ? MSGS_VENDIDO : MSGS;
    var msg = msgs[i % msgs.length]; i++;
    modo('wake');
    depois(function () { modo('dance'); pular(); }, 1300);
    depois(function () { modo('talk'); bubble.textContent = msg; bubble.classList.add('imo-show'); pular(); chamarZap(); }, 3000);
    depois(function () { bubble.classList.remove('imo-show'); modo('idle'); }, 9500);
    depois(function () { modo('lie'); }, 12000);
    depois(function () { modo('sleep'); }, 13000);
    depois(ciclo, CICLO);
  }
  function sincronizar() {
    var zap = document.querySelector('.zap-flutuante');
    if (zap) document.body.classList.add('imo-com-avatar');
    var visivel = !!zap && !oculto() && !document.querySelector('dialog[open]') && !document.querySelector('[data-digitando]');
    if (visivel === ativo) return;
    ativo = visivel;
    montar();
    parar();
    bubble.classList.remove('imo-show');
    root.hidden = !visivel;
    if (visivel) { modo('sleep'); depois(ciclo, PRIMEIRA); }
  }
  /* Reage à rolagem: se estiver dormindo, acorda, dá um pulinho e volta a cochilar. */
  function reagir() {
    if (!ativo || !dormindo || Date.now() - ultimaReacao < 6000) return;
    ultimaReacao = Date.now();
    modo('wake'); pular();
    setTimeout(function () { if (ativo && spr.className.indexOf('imo--wake') >= 0) modo('sleep'); }, 1500);
  }
  function iniciar() {
    sincronizar();
    window.addEventListener('scroll', reagir, { passive: true });
    // O imovel.js redesenha a página, abre o visualizador e marca a digitação: acompanha tudo.
    new MutationObserver(sincronizar).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['hidden', 'open', 'data-digitando'] });
  }
  // Baixa a folha de sprites sem pressa, depois que a página carregou, para o cachorrinho já estar pronto quando aparecer.
  window.addEventListener('load', function () { setTimeout(function () { new Image().src = FOLHA; }, 1200); });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
  else iniciar();
})();
