#!/usr/bin/env node
// Diz onde uma página foge do design system. Uso: node conferir.mjs relatorio.html [outro.html]
// Sai 0 se nada foge, 1 se algo foge, 2 se não deu para ler. Só Node, sem dependência.
import { readFileSync, realpathSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const AQUI = new URL('./', import.meta.url);
const LETRA_MINIMA = 16;
const DADOS = new Set(['--v', '--teto', '--fim', '--agora', '--antes']);
const ESTADOS = { bom: 'bom', medio: 'médio', ruim: 'ruim', cedo: 'cedo demais', 'sem-dado': 'sem dado' };
const PEDE_CLASSE = { table: 'tabela', details: 'abre', nav: 'abas', figure: 'grafico', header: 'topo', footer: 'rodape' };
const SEM_ESTILO = new Set(['small', 'sub', 'sup', 'big', 'font', 'h4', 'h5', 'h6', 'center', 'marquee']);
const DO_MODELO = ['Frete Simples', 'Agenda da Clínica', 'Caderno de Receitas'];
const SIMBOLO_MOONSHOT = ['M16.1 34.45', 'M16.9 35.84', 'M14.68 32.6'];
const VAZIAS = new Set('area base br col embed hr img input link meta source track wbr'.split(' '));
const CRUAS = new Set(['script', 'style', 'title', 'textarea']);
const FECHA_SOZINHA = { li: ['li'], tr: ['tr', 'td', 'th'], td: ['td', 'th'], th: ['td', 'th'], dt: ['dt', 'dd'], dd: ['dt', 'dd'] };
const ATE = new Set(['ul', 'ol', 'table', 'thead', 'tbody', 'dl', 'div', 'section']);
const COR_ATRIBUTO = ['fill', 'stroke', 'color', 'stop-color', 'flood-color', 'bgcolor', 'bordercolor', 'background'];
const NOMES = new Set(('aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown burlywood cadetblue chartreuse chocolate coral '
  + 'cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred '
  + 'darksalmon darkseagreen darkslateblue darkslategray darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite '
  + 'forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen '
  + 'lemonchiffon lightblue lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon lightseagreen lightskyblue lightslategray '
  + 'lightslategrey lightsteelblue lightyellow lime limegreen linen magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue '
  + 'mediumspringgreen mediumturquoise mediumvioletred midnightblue mintcream mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid '
  + 'palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum powderblue purple rebeccapurple red rosybrown royalblue saddlebrown salmon '
  + 'sandybrown seagreen seashell sienna silver skyblue slateblue slategray slategrey snow springgreen steelblue tan teal thistle tomato turquoise violet wheat white '
  + 'whitesmoke yellow yellowgreen').split(' '));

// ---------- leitura do HTML ----------
const solta = (s) => s.replace(/&(#x[\da-f]+|#\d+|nbsp|amp|lt|gt|quot|apos);/gi, (_, e) => {
  if (e[0] === '#') return String.fromCodePoint(e[1].toLowerCase() === 'x' ? parseInt(e.slice(2), 16) : Number(e.slice(1)));
  return { nbsp: ' ', amp: '&', lt: '<', gt: '>', quot: '"', apos: "'" }[e.toLowerCase()];
});
function ler(html) {
  const quebras = [...html.matchAll(/\n/g)].map((m) => m.index);
  const linha = (i) => { let a = 0, b = quebras.length; while (a < b) { const m = (a + b) >> 1; quebras[m] < i ? a = m + 1 : b = m; } return a + 1; };
  const raiz = { tag: '#raiz', attrs: {}, filhos: [], linha: 1 }, todos = [], re = /<!--[\s\S]*?-->|<!doctype[^>]*>|<(\/?)([a-z][\w:-]*)((?:"[^"]*"|'[^']*'|[^'">])*)>/gi;
  let atual = raiz, fim = 0, m;
  const texto = (a, b) => { if (b > a) atual.filhos.push({ texto: solta(html.slice(a, b)), pai: atual, linha: linha(a + (html.slice(a, b).match(/^\s*/)[0].length)) }); };
  while ((m = re.exec(html))) {
    texto(fim, m.index); fim = re.lastIndex;
    if (!m[2]) continue;
    const tag = m[2].toLowerCase();
    if (m[1]) { let n = atual; while (n && n.tag !== tag) n = n.pai; if (n?.pai) atual = n.pai; continue; }
    if (FECHA_SOZINHA[tag]) for (let n = atual; n.pai && !ATE.has(n.tag); n = n.pai) if (FECHA_SOZINHA[tag].includes(n.tag)) atual = n.pai;
    const attrs = {};
    for (const a of m[3].matchAll(/([^\s=/"'>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g)) attrs[a[1].toLowerCase()] ??= solta(a[2] ?? a[3] ?? a[4] ?? '');
    const el = { tag, attrs, filhos: [], pai: atual, linha: linha(m.index), classes: (attrs.class ?? '').split(/\s+/).filter(Boolean) };
    atual.filhos.push(el); todos.push(el);
    if (CRUAS.has(tag)) {
      const f = html.slice(fim).search(new RegExp(`</${tag}\\s*>`, 'i')), ate = f < 0 ? html.length : fim + f;
      el.cru = html.slice(fim, ate); fim = re.lastIndex = ate;
      if (f >= 0) { re.exec(html); fim = re.lastIndex; }
      continue;
    }
    if (!VAZIAS.has(tag) && !/\/\s*$/.test(m[3])) atual = el;
  }
  texto(fim, html.length);
  return { raiz, todos };
}
const tem = (el, c) => el.classes?.includes(c);
const sobe = (el, ate) => { for (let n = el; n; n = n.pai) if (ate(n)) return n; return null; };
const desce = (el) => el.filhos.flatMap((f) => (f.texto === undefined ? [f, ...desce(f)] : []));
const fala = (el) => (el.texto ?? el.filhos.map(fala).join(' ')).replace(/\s+/g, ' ').trim();

// ---------- leitura do CSS ----------
const regras = (css) => css.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\s+/g, ' ').replace(/\s*([{}:;,>])\s*/g, '$1').replace(/;}/g, '}').split('}').map((r) => r.trim()).filter(Boolean);
const declaracoes = (css) => [...css.matchAll(/(?:^|[{;\s])(-{0,2}[a-z][\w-]*)\s*:\s*([^;{}]+)/gi)].map((m) => [m[1].toLowerCase(), m[2].trim()]);

export function conferir(html, css = readFileSync(new URL('moonshot.css', AQUI), 'utf8')) {
  const achados = [], ve = (linha, regra, oque, conserto) => { if (!achados.some((a) => a.linha === linha && a.regra === regra && a.oque === oque)) achados.push({ linha, regra, oque, conserto }); };
  const { raiz, todos } = ler(html);
  const semTexto = css.replace(/\/\*[\s\S]*?\*\//g, '').replace(/url\("[^"]*"\)|'[^']*'/g, '');
  const classes = new Set([...semTexto.matchAll(/\.([a-z][\w-]*)/gi)].map((m) => m[1])), variaveis = new Set([...css.matchAll(/(--mf-[\w-]+)\s*:/g)].map((m) => m[1]));
  const ids = new Map(), estilos = todos.filter((e) => e.tag === 'style'), scripts = todos.filter((e) => e.tag === 'script');

  const cor = (valor, linha, onde) => {
    const v = valor.replace(/url\([^)]*\)/g, ''), soltas = [...(v.match(/#[\da-f]{3,8}\b/gi) ?? []), ...(v.match(/\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color|color-mix|light-dark)\(/gi) ?? []).map((x) => `${x}...)`),
      ...v.replace(/var\([^)]*\)/g, ' ').split(/[^\w#-]+/).filter((x) => NOMES.has(x.toLowerCase()))];
    for (const c of soltas) ve(linha, 'cor', `${onde}: ${c}`, 'use uma variável --mf-* ou currentColor');
    for (const [, n] of v.matchAll(/var\(\s*(--[\w-]+)/g)) if (!variaveis.has(n)) ve(linha, 'cor', `${onde}: ${n} não existe no moonshot.css`, 'use uma variável --mf-*');
  };
  const declara = (lista, linha, onde) => {
    for (const [p, v] of lista) {
      if (/color|background|fill|stroke|border|outline|shadow/.test(p) || p.startsWith('--')) cor(v, linha, `${onde}, ${p}`);
      if (/shadow/.test(p) || /drop-shadow\(/.test(v)) ve(linha, 'sombra', `${onde}: ${p}`, 'tire: separe com cartão, fio ou espaço');
      if (/gradient\(/.test(v)) ve(linha, 'degradê', `${onde}: ${p}`, 'tire: use uma cor só');
      if (p === 'font-size' || p === 'font') {
        const t = v.match(/(\d*\.?\d+)(px|rem|em|pt|%|vw|vh)/), px = t && Number(t[1]) * { px: 1, rem: 16, em: 16, pt: 4 / 3, '%': .16, vw: 3.9, vh: 0 }[t[2]];
        if (t ? px < LETRA_MINIMA : /small|smaller/.test(v)) ve(linha, 'letra', `${onde}: ${v}`, `nada abaixo de ${LETRA_MINIMA}px`);
      }
      if ((p === 'font-family' || p === 'font') && !/var\(--mf-letra\)|inherit/.test(v)) ve(linha, 'letra', `${onde}: outra família, ${v}`, 'use var(--mf-letra)');
      if (/url\(\s*["']?(?!data:|#|["'])/.test(v)) ve(linha, 'externo', `${onde}: ${v.slice(0, 60)}`, 'embuta como data: ou tire');
    }
  };

  // O CSS da página é o moonshot.css, inteiro e só ele.
  const oficial = regras(css), daPagina = estilos.flatMap((e) => regras(e.cru).map((r) => ({ r, linha: e.linha }))), escritas = new Set(daPagina.map((x) => x.r)), certas = new Set(oficial);
  const faltam = oficial.filter((r) => !escritas.has(r));
  if (faltam.length) ve(estilos[0]?.linha ?? 1, 'css', `faltam ${faltam.length} de ${oficial.length} regras do moonshot.css, a primeira é ${faltam[0].slice(0, 50)}`, 'cole o arquivo inteiro dentro de <style>');
  for (const { r, linha } of daPagina) if (!certas.has(r)) {
    const onde = r.slice(0, r.lastIndexOf('{') < 0 ? 40 : r.lastIndexOf('{')).slice(-40) || 'regra solta';
    ve(linha, 'css', `regra que não é do moonshot.css: ${onde}`, 'tire: use as classes que existem');
    if (/@import/.test(r)) ve(linha, 'externo', `@import em <style>`, 'embuta ou tire');
    declara(declaracoes(r.slice(r.lastIndexOf('{') + 1)), linha, onde);
  }

  for (const e of todos) {
    const a = e.attrs, L = e.linha, nome = `<${e.tag}${e.classes.length ? ` class="${e.classes.join(' ')}"` : ''}>`;
    if (a.id) ids.has(a.id) ? ve(L, 'endereço', `id repetido: ${a.id}`, 'um id por página') : ids.set(a.id, e);
    for (const c of e.classes) if (!classes.has(c)) ve(L, 'classe', `${c} não existe no moonshot.css`, 'troque pela classe do componente, no DESIGN.md');
    if (PEDE_CLASSE[e.tag] && !tem(e, PEDE_CLASSE[e.tag])) ve(L, 'classe', `<${e.tag}> sem a classe ${PEDE_CLASSE[e.tag]}`, `use <${e.tag} class="${PEDE_CLASSE[e.tag]}">`);
    if (SEM_ESTILO.has(e.tag)) ve(L, 'letra', `<${e.tag}> não tem estilo no sistema`, 'use p, h2, h3 ou uma classe');
    if (e.tag === 'text' && sobe(e, (n) => n.tag === 'svg')) ve(L, 'letra', 'texto dentro de desenho encolhe com ele', 'ponha a palavra no HTML, ao lado');

    // style="" só leva dado.
    if ('style' in a) {
      const d = a.style.split(';').map((x) => x.trim()).filter(Boolean).map((x) => [x.slice(0, x.indexOf(':')).trim().toLowerCase(), x.slice(x.indexOf(':') + 1).trim()]);
      const estilo = d.filter(([p]) => !DADOS.has(p));
      for (const [p] of estilo) ve(L, 'estilo em linha', `${nome}: ${p}`, `style só leva dado: ${[...DADOS].join(', ')}`);
      declara(estilo, L, nome);
      const n = Object.fromEntries(d.filter(([p]) => DADOS.has(p)));
      for (const [p, v] of Object.entries(n)) if (!/^\d+(\.\d+)?$/.test(v)) ve(L, 'dado', `${nome}: ${p}:${v}`, 'só número, com ponto e sem unidade');
      else if (!tem(e, 'mostrador') && Number(v) > 100) ve(L, 'dado', `${nome}: ${p}:${v} passa de 100`, 'a conta é sobre o maior valor do gráfico: valor ÷ maior × 100');
    }
    for (const p of COR_ATRIBUTO) if (a[p]) cor(a[p], L, `${nome} ${p}`);
    if (/^(linear|radial)gradient$/.test(e.tag)) ve(L, 'degradê', nome, 'tire: use uma cor só');
    if (e.tag === 'filter' || a.filter) ve(L, 'sombra', `${nome} com filtro`, 'tire');
    if (a['font-size']) declara([['font-size', /^[\d.]+$/.test(a['font-size']) ? `${a['font-size']}px` : a['font-size']]], L, nome);

    // A página abre sozinha: de fora, só a letra.
    const fora = (u, oque) => { if (u && !/^(data:|blob:|#)/i.test(u.trim())) ve(L, 'externo', `${oque}: ${u.slice(0, 70)}`, 'embuta na página: de fora, só a letra Barlow'); };
    if (e.tag === 'link') {
      const u = a.href ?? '', rel = (a.rel ?? '').toLowerCase();
      if (/^https:\/\/fonts\.googleapis\.com\/css2\?/.test(u)) { if (/family=(?!Barlow(?:[:&]|$))/.test(u)) ve(L, 'letra', `outra família: ${u}`, 'só Barlow'); }
      else if (!/^(canonical|alternate|author|license)$/.test(rel) && !(/^(preconnect|dns-prefetch)$/.test(rel) && /^https:\/\/fonts\.(googleapis|gstatic)\.com\/?$/.test(u))) fora(u, '<link>');
    }
    if (['script', 'img', 'iframe', 'video', 'audio', 'source', 'embed', 'track', 'input'].includes(e.tag)) fora(a.src, `<${e.tag}>`);
    if (a.srcset) fora(a.srcset, `<${e.tag}> srcset`);
    if (a.poster) fora(a.poster, '<video> poster');
    if (e.tag === 'object') fora(a.data, '<object>');
    if (['use', 'image', 'feimage'].includes(e.tag)) fora(a.href ?? a['xlink:href'], `<${e.tag}>`);
    if (e.tag === 'script' && /\b(?:fetch|import|importScripts)\s*\(|XMLHttpRequest|WebSocket|EventSource|sendBeacon/.test(e.cru ?? '')) ve(L, 'externo', 'o script busca dado fora da página', 'grave o dado dentro da página');

    // Imagem e desenho dizem o que são.
    if (e.tag === 'img' && !a.alt?.trim() && a['aria-hidden'] !== 'true') ve(L, 'imagem', '<img> sem texto', 'escreva o alt, ou aria-hidden="true" se for só enfeite');
    if (['svg', 'canvas'].includes(e.tag) && a['aria-hidden'] !== 'true' && !(a.role === 'img' && a['aria-label']?.trim())) ve(L, 'imagem', `<${e.tag}> sem texto`, 'role="img" e aria-label, ou aria-hidden="true"');
    for (const c of ['regua', 'faixa', 'trilho']) if (tem(e, c) && !(a.role === 'img' && /[a-zà-ú]{3}/i.test(a['aria-label'] ?? ''))) ve(L, 'imagem', `${nome} sem texto`, 'role="img" e aria-label com o que o desenho diz');

    // Estado: cor, ícone e palavra, os três.
    const est = Object.keys(ESTADOS).filter((c) => tem(e, c));
    if (tem(e, 'estado') || tem(e, 'luz')) {
      const icone = desce(e).filter((x) => x.tag === 'use').map((x) => x.attrs.href), palavra = fala(e), luz = tem(e, 'luz');
      if (est.length !== 1) ve(L, 'estado', `${nome}: precisa de um estado, tem ${est.length}`, `um só de: ${Object.keys(ESTADOS).join(', ')}`);
      if (!/[a-zà-ú]{3}/i.test(palavra)) ve(L, 'estado', `${nome} sem palavra`, 'escreva o estado ao lado do ícone');
      if (est.length === 1 && !icone.includes(luz ? '#i-luz' : `#i-${est[0]}`)) ve(L, 'estado', `${nome} sem o ícone dele`, `ponha o ícone ${luz ? '#i-luz' : `#i-${est[0]}`}`);
      const outro = Object.entries(ESTADOS).find(([c, p]) => c !== est[0] && palavra.toLowerCase() === p);
      if (est.length === 1 && outro) ve(L, 'estado', `${nome} diz "${palavra}"`, `a classe é ${est[0]}: cor e palavra têm de dizer o mesmo`);
    } else if (est.length) ve(L, 'estado', `${nome}: cor de estado sem ícone nem palavra`, 'use <span class="estado ...">');

    // O desenho e o texto dizem o mesmo número.
    const num = (s) => Number((s.match(/\d+(?:[.,]\d+)?/)?.[0] ?? 'x').replace(',', '.')), dado = (k) => Number((a.style ?? '').match(new RegExp(`(?:^|[;\\s])${k}\\s*:\\s*([\\d.]+)`))?.[1] ?? NaN);
    if (tem(e, 'mostrador')) {
      const v = dado('--v'), teto = dado('--teto'), fim = dado('--fim') || 100, b = desce(e).find((x) => x.tag === 'b');
      if (Number.isNaN(v) || Number.isNaN(teto)) ve(L, 'dado', 'mostrador sem --v ou sem --teto', 'mostrador é para limite: diga o valor e o teto');
      else {
        if (!b || Math.abs(num(fala(b)) - v) > .5) ve(L, 'dado', `o ponteiro diz ${v} e o texto diz ${b ? fala(b) : 'nada'}`, 'use o mesmo número');
        if (teto > fim) ve(L, 'dado', `teto ${teto} fora da escala, que acaba em ${fim}`, 'aumente --fim');
        if (v > teto && !desce(e).some((x) => tem(x, 'estado') && tem(x, 'ruim'))) ve(L, 'estado', `mostrador em ${v}, teto ${teto}: passou e não diz`, 'ponha <span class="estado ruim"> com "Passou do teto"');
      }
    }
    if (tem(e, 'trilho')) { const v = dado('--v'); if (Number.isNaN(v) || Math.abs(num(a['aria-label'] ?? '') - v) > .5) ve(L, 'dado', `o trilho diz ${v} e o aria-label diz "${a['aria-label'] ?? ''}"`, 'use o mesmo número'); }
    if (tem(e, 'numero')) {
      const r = desce(e).find((x) => tem(x, 'regua')), s = desce(e).find((x) => tem(x, 'estado')), v = Number(r?.attrs.style?.match(/--agora\s*:\s*([\d.]+)/)?.[1] ?? NaN), dele = s && ['ruim', 'medio', 'bom'].findIndex((c) => tem(s, c));
      if (s && dele >= 0 && !Number.isNaN(v) && (v < dele * 100 / 3 - 1 || v > (dele + 1) * 100 / 3 + 1)) ve(r.linha, 'dado', `a régua está em ${v} e o estado diz "${fala(s)}"`, 'ruim vai de 0 a 33, médio de 33 a 67, bom de 67 a 100');
    }
    if (tem(e, 'tabela')) for (const td of desce(e).filter((x) => x.tag === 'td' && !x.attrs['data-r'] && x.pai.filhos.filter((f) => f.tag)[0] !== x)) ve(td.linha, 'tabela', 'célula sem data-r', 'repita o nome da coluna em data-r: no celular o cabeçalho some');

    // A dica repete o que está escrito: no papel e no celular ela não aparece.
    if (a['data-dica']) {
      const escrito = new Set(fala(sobe(e, (n) => n.tag === 'section' || tem(n, 'pagina')) ?? raiz).match(/\d+(?:[.,]\d+)*/g)), so = [...new Set(a['data-dica'].match(/\d+(?:[.,]\d+)*/g))].filter((n) => !escrito.has(n));
      if (so.length) ve(L, 'dica', `${so.join(', ')} só aparece na dica "${a['data-dica']}"`, 'escreva também na linha, na legenda ou em "Ver em tabela", no mesmo bloco');
    }

    // Botão que leva a algum lugar.
    if ((tem(e, 'botao') || tem(e, 'ir')) && e.tag === 'a' && !(a.href ?? '').replace(/^#$/, '').trim()) ve(L, 'botão', `"${fala(e)}" não leva a lugar nenhum`, 'ponha o endereço, ou tire o botão');
    if (e.tag === 'button' && scripts.length < 2) ve(L, 'botão', `"${fala(e)}" não faz nada numa página parada`, 'use <a class="botao" href="...">');
  }

  for (const e of todos) {
    const h = e.attrs.href;
    if ((e.tag === 'a' || e.tag === 'use') && h?.length > 1 && h[0] === '#' && !ids.has(decodeURIComponent(h.slice(1)))) ve(e.linha, 'endereço', `${h} não existe na página`, e.tag === 'use' ? 'use um ícone do bloco PEÇAS, ou acrescente o seu lá' : 'aponte para um id que existe');
  }

  // Percentual com a base no mesmo componente, ou num class="base" do mesmo bloco.
  const CONTA = /\d[\d.,]*\s*[a-zà-ú]{0,10}\s+(?:de|em|entre|para)\s+\d/i, BASE = /\bbase:?\s+\d/i, PEDACO = new Set(['p', 'li', 'tr', 'dd', 'figure', 'summary', 'h1', 'h2', 'h3']), CAIXA = ['numero', 'mostrador', 'medida', 'aviso', 'resumo', 'vazio'];
  const anda = (n) => {
    if (n.texto === undefined) { if (!CRUAS.has(n.tag)) n.filhos.forEach(anda); return; }
    for (const m of n.texto.matchAll(/\d+(?:[.,]\d+)?\s?%/g)) {
      const antes = n.texto.slice(0, m.index), depois = n.texto.slice(m.index + m[0].length);
      if (/(?:teto|limite|meta|mínimo|máximo|acima|abaixo|até|bom é|ruim é)\s*(?:de|em|é|:)?\s*$/i.test(antes) || /^\s*(?:ou mais|ou menos)/i.test(depois)) continue;
      if (/^\s+(?:de|em|entre|d[ao]s?)\s+(?:\S+\s+)?\d/i.test(depois)) continue;
      const perto = []; for (let x = n.pai; x && x.tag !== 'section'; x = x.pai) if (PEDACO.has(x.tag) || CAIXA.some((c) => tem(x, c))) perto.push(x);
      const limite = perto.some((x) => (tem(x, 'mostrador') || desce(x).some((y) => tem(y, 'trilho'))) && /teto|limite/i.test(fala(x)));
      const bloco = sobe(n.pai, (x) => x.tag === 'section' || x.tag === 'body') ?? raiz;
      if (limite || perto.some((x) => { const f = fala(x).replace(/\d+(?:[.,]\d+)?\s?%/g, ' '); return CONTA.test(f) || BASE.test(f); }) || desce(bloco).some((x) => tem(x, 'base') && /\d/.test(fala(x)))) continue;
      ve(n.linha, 'percentual', `${m[0]} sem a base por perto`, 'escreva a conta ao lado ("7 de 16"), ou um class="base" no topo do bloco');
    }
  };
  anda(raiz);

  // A página inteira.
  const conta = (t) => todos.filter((e) => e.tag === t), h1 = conta('h1'), produto = todos.find((e) => tem(e, 'produto'));
  if (!conta('html')[0]?.attrs.lang) ve(1, 'página', '<html> sem lang', 'lang="pt-BR"');
  if (!conta('title')[0]?.cru?.trim()) ve(1, 'página', 'sem <title>', 'diga o nome do produto e o assunto');
  if (!conta('meta').some((e) => e.attrs.name === 'viewport')) ve(1, 'página', 'sem meta viewport', 'sem ela, o celular mostra a página encolhida');
  if (h1.length !== 1) ve(h1[1]?.linha ?? 1, 'página', `${h1.length} títulos <h1>`, 'um só, com a conclusão');
  if (!todos.some((e) => tem(e, 'pagina'))) ve(1, 'página', 'sem <div class="pagina">', 'tudo mora dentro dela');
  if (produto && SIMBOLO_MOONSHOT.some((s) => desce(produto).some((x) => x.attrs.d?.startsWith(s))) && fala(produto) !== 'Moonshot Factory') ve(produto.linha, 'símbolo', `símbolo da Moonshot com o nome "${fala(produto)}"`, 'troque pelo símbolo do seu produto, ou deixe só o nome');
  const corpo = todos.find((e) => tem(e, 'pagina')) ?? raiz, tudo = fala(corpo), sobra = DO_MODELO.filter((x) => tudo.includes(x));
  if (sobra.length && !todos.some((e) => tem(e, 'etiqueta') && /exemplo/i.test(fala(e)))) ve(corpo.linha, 'sobra', `texto do modelo: ${sobra.join(', ')}`, 'troque pelo seu dado');
  return achados.sort((a, b) => a.linha - b.linha);
}

const direto = () => { try { return realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url)); } catch { return false; } };
if (direto()) {
  const arquivos = process.argv.slice(2);
  if (!arquivos.length) { console.error('Uso: node conferir.mjs relatorio.html'); process.exit(2); }
  let ruins = 0;
  for (const f of arquivos) {
    let html; try { html = readFileSync(f, 'utf8'); } catch (e) { console.error(`${f}: não deu para ler (${e.code})`); process.exit(2); }
    const l = conferir(html); ruins += l.length;
    for (const a of l) console.log(`${f}:${a.linha}  [${a.regra}]  ${a.oque}\n    conserto: ${a.conserto}`);
    console.log(l.length ? `${f}: ${l.length} ${l.length === 1 ? 'ponto foge' : 'pontos fogem'} do design system.` : `${f}: tudo no design system.`);
  }
  process.exit(ruins ? 1 : 0);
}
