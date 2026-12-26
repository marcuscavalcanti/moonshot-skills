// Cada regra do conferidor com um caso ruim que ela pega. Uso: node --test conferir.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { conferir } from './conferir.mjs';

const le = (n) => readFileSync(new URL(n, import.meta.url), 'utf8'), css = le('moonshot.css'), modelo = le('modelo.html'), design = le('DESIGN.md');
const pecas = modelo.slice(modelo.indexOf('<svg class="pecas"'), modelo.indexOf('</svg>', modelo.indexOf('<svg class="pecas"')) + 6);
const pagina = (corpo, { cabeca = '', estilo = css, titulo = '<h1>Tudo certo.</h1>' } = {}) => `<!doctype html><html lang="pt-BR"><head><meta name="viewport" content="width=device-width"><title>Teste</title>${cabeca}<style>${estilo}</style></head><body>${pecas}<div class="pagina" id="inicio">${titulo}${corpo}</div></body></html>`;
const regrasDe = (html) => [...new Set(conferir(html).map((a) => a.regra))];
const ic = (n) => `<svg class="i" aria-hidden="true"><use href="#i-${n}"/></svg>`;

test('o modelo e a página mínima passam', () => {
  assert.deepEqual(conferir(modelo), []);
  assert.deepEqual(conferir(pagina('<p>Oi.</p>')), []);
});

test('todo HTML do DESIGN.md passa, junto, numa página só', () => {
  const l = [...design.matchAll(/```html\n([\s\S]*?)```/g)].map((m) => m[1]);
  assert.ok(l.length >= 14);
  assert.deepEqual(conferir(pagina(l.map((x) => `<section class="bloco">${x}</section>`).join('\n'), { titulo: '' })), []);
});

test('toda classe do CSS está no modelo e no DESIGN.md', () => {
  const sem = css.replace(/\/\*[\s\S]*?\*\//g, '').replace(/url\("[^"]*"\)|'[^']*'/g, ''), classes = [...new Set([...sem.matchAll(/\.([a-z][\w-]*)/gi)].map((m) => m[1]))];
  const corpo = modelo.slice(modelo.indexOf('</style>')), usa = (t, c) => new RegExp(`(?<![\\w-])${c}(?![\\w-])`).test(t);
  assert.ok(classes.length > 60);
  assert.deepEqual(classes.filter((c) => !usa(corpo, c)), []);
  // Peças de dentro do ícone e do script não precisam de explicação.
  assert.deepEqual(classes.filter((c) => !/^(mo-|luz-|pecas$|dica$|ligada$|pagina$)/.test(c) && !usa(design, c)), []);
});

test('as cores do DESIGN.md são as do CSS, e os dois escuros são iguais', () => {
  const bloco = (de) => { const i = css.indexOf(de); return Object.fromEntries([...css.slice(i, css.indexOf('}', i)).matchAll(/(--mf-[\w-]+):\s*(#[\da-f]{6});/g)].map((m) => [m[1], m[2]])); };
  const claro = bloco(':root {'), escuro = bloco(":root:not([data-theme='light'])");
  assert.equal(Object.keys(claro).length, 21);
  assert.deepEqual(escuro, bloco(":root[data-theme='dark']"));
  assert.deepEqual(Object.keys(claro), Object.keys(escuro));
  for (const [n, v] of Object.entries(claro)) {
    const linha = design.split('\n').find((l) => l.startsWith('|') && (l.includes(`\`${n}\``) || (n.startsWith('--mf-cubo-') && l.includes('--mf-cubo-1'))));
    assert.ok(linha?.includes(v) && linha.includes(escuro[n]), n);
  }
});

const ruins = {
  'cor em atributo': ['cor', '<svg role="img" aria-label="Um ponto"><circle r="4" fill="#ff0000"/></svg>'],
  'cor pelo nome': ['cor', '<svg role="img" aria-label="Um ponto"><circle r="4" fill="tomato"/></svg>'],
  'cor por função': ['cor', '<svg role="img" aria-label="Um ponto"><circle r="4" stroke="rgb(1 2 3)"/></svg>'],
  'variável que não existe': ['cor', '<svg role="img" aria-label="Um ponto"><circle r="4" fill="var(--roxo)"/></svg>'],
  'cor em linha': ['cor', '<p style="color:#123456">Oi.</p>'],
  'letra pequena em linha': ['letra', '<p style="font-size:13px">Oi.</p>'],
  'letra pequena por elemento': ['letra', '<p><small>Oi.</small></p>'],
  'letra em rem': ['letra', '<p style="font-size:.8rem">Oi.</p>'],
  'outra família': ['letra', '<p style="font-family:Inter">Oi.</p>'],
  'texto dentro do desenho': ['letra', '<svg role="img" aria-label="Oi"><text>Oi</text></svg>'],
  'sombra em linha': ['sombra', '<p style="box-shadow:0 1px 2px var(--mf-fio)">Oi.</p>'],
  'degradê em linha': ['degradê', '<p style="background:linear-gradient(var(--mf-fio),var(--mf-cartao))">Oi.</p>'],
  'degradê no desenho': ['degradê', '<svg role="img" aria-label="Oi"><linearGradient id="g"></linearGradient></svg>'],
  'filtro no desenho': ['sombra', '<svg role="img" aria-label="Oi" filter="url(#f)"></svg>'],
  'estilo em linha': ['estilo em linha', '<p style="margin-top:9px">Oi.</p>'],
  'classe inventada': ['classe', '<div class="cartao cartao-azul">Oi.</div>'],
  'tabela sem classe': ['classe', '<table><tbody><tr><th scope="row">Oi</th></tr></tbody></table>'],
  'estado sem palavra': ['estado', `<span class="estado bom">${ic('bom')}</span>`],
  'estado sem ícone': ['estado', '<span class="estado bom">Bom</span>'],
  'estado sem tipo': ['estado', `<span class="estado">${ic('bom')}Bom</span>`],
  'estado que se desmente': ['estado', `<span class="estado bom">${ic('bom')}Ruim</span>`],
  'cor de estado solta': ['estado', '<p class="ruim">Caiu muito.</p>'],
  'passou do teto e não diz': ['estado', '<div class="mostrador" style="--v:90;--teto:85"><svg role="img" aria-label="90%, teto em 85%"><use href="#mostrador"/></svg><div class="mostrador-texto"><b>90%</b><span>Teto 85%.</span></div></div>'],
  'imagem de fora': ['externo', '<img src="https://exemplo.com/a.png" alt="Loja">'],
  'imagem ao lado do arquivo': ['externo', '<img src="a.png" alt="Loja">'],
  'script de fora': ['externo', '<script src="https://exemplo.com/a.js"></script>'],
  'script que busca dado': ['externo', '<script>fetch("dados.json")</script>'],
  'imagem sem texto': ['imagem', '<img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=">'],
  'desenho sem texto': ['imagem', '<svg viewBox="0 0 9 9"><path d="M0 0h9"/></svg>'],
  'régua sem texto': ['imagem', '<div class="regua" style="--agora:50"><i></i><i></i><i></i></div>'],
  'percentual sem base': ['percentual', '<p>A taxa é de 40% nesta semana.</p>'],
  'percentual com meta e sem base': ['percentual', '<ul class="lista"><li>Certo de primeira: 40%. Meta: 60%.</li></ul>'],
  'dado fora da escala': ['dado', '<ul class="barras"><li><span>Sul</span><span class="barra"><i class="s-azul" style="--v:140"></i></span><b>7</b></li></ul>'],
  'dado com unidade': ['dado', '<ul class="barras"><li><span>Sul</span><span class="barra"><i class="s-azul" style="--v:40px"></i></span><b>7</b></li></ul>'],
  'ponteiro e texto diferentes': ['dado', '<div class="mostrador" style="--v:26;--teto:85"><svg role="img" aria-label="62%, teto em 85%"><use href="#mostrador"/></svg><div class="mostrador-texto"><b>62%</b><span>Teto 85%.</span></div></div>'],
  'mostrador sem teto': ['dado', '<div class="mostrador" style="--v:62"><svg role="img" aria-label="62"><use href="#mostrador"/></svg><div class="mostrador-texto"><b>62</b></div></div>'],
  'teto fora da escala': ['dado', '<div class="mostrador" style="--v:18;--teto:50;--fim:40"><svg role="img" aria-label="18, teto em 50"><use href="#mostrador"/></svg><div class="mostrador-texto"><b>18</b></div></div>'],
  'trilho e texto diferentes': ['dado', '<div class="trilho" role="img" aria-label="26% do mês" style="--v:62"></div>'],
  'régua e estado diferentes': ['dado', `<div class="numero"><h3>Prazo</h3><div class="numero-valor"><b>9</b><span class="estado bom">${ic('bom')}Bom</span></div><div class="regua" role="img" aria-label="Régua: agora em 20 de 100" style="--agora:20"><i></i><i></i><i></i></div></div>`],
  'célula sem o nome da coluna': ['tabela', '<table class="tabela"><tbody><tr><th scope="row">Oi</th><td>3</td></tr></tbody></table>'],
  'número só na dica': ['dica', '<ul class="barras"><li data-dica="Sul: 7 de 31"><span>Sul</span><span class="barra"><i class="s-azul" style="--v:40"></i></span><b>7</b></li></ul>'],
  'botão que não leva a lugar nenhum': ['botão', '<a class="botao" href="#">Decidir</a>'],
  'botão parado': ['botão', '<button type="button" class="botao">Decidir</button>'],
  'link para o que não existe': ['endereço', '<p><a href="#nada">Ver</a></p>'],
  'ícone que não existe': ['endereço', '<svg class="i" aria-hidden="true"><use href="#i-foguete"/></svg>'],
  'id repetido': ['endereço', '<p id="a">Oi.</p><p id="a">Oi.</p>'],
  'dois títulos': ['página', '<h1>Outro.</h1>'],
  'símbolo da Moonshot em outro produto': ['símbolo', '<div class="produto"><svg viewBox="0 0 64 64" aria-hidden="true"><path d="M16.1 34.45L31.45 43.32Z" fill="var(--mf-cubo-1)"/></svg><span>Rota Certa</span></div>'],
  'texto do modelo': ['sobra', '<p>Frete Simples vai bem.</p>'],
};
for (const [nome, [regra, corpo]] of Object.entries(ruins)) test(`pega: ${nome}`, () => assert.ok(regrasDe(pagina(corpo)).includes(regra), `esperava "${regra}", veio ${JSON.stringify(conferir(pagina(corpo)))}`));

const comEstilo = { 'regra a mais': ['css', '.cartao{margin:3px}'], 'cor a mais': ['cor', '.cartao{background:#fff}'], 'letra pequena no CSS': ['letra', '.apoio{font-size:12px}'], 'sombra no CSS': ['sombra', '.cartao{box-shadow:0 0 4px var(--mf-fio)}'], 'degradê no CSS': ['degradê', '.cartao{background:linear-gradient(var(--mf-fio),var(--mf-cartao))}'], 'folha importada no CSS': ['externo', '@import "outra.css";'], 'arquivo de fora no CSS': ['externo', '.cartao{background:url(fundo.png)}'] };
for (const [nome, [regra, extra]] of Object.entries(comEstilo)) test(`pega: ${nome}`, () => assert.ok(regrasDe(pagina('<p>Oi.</p>', { estilo: css + extra })).includes(regra)));

test('pega: CSS que falta, CSS mexido, folha de fora e outra letra', () => {
  assert.deepEqual(regrasDe(pagina('<p>Oi.</p>', { estilo: '' })), ['css']);
  assert.ok(regrasDe(pagina('<p>Oi.</p>', { estilo: css.replace('--mf-acao: #154bb0', '--mf-acao: #7700ff') })).includes('cor'));
  assert.deepEqual(regrasDe(pagina('<p>Oi.</p>', { cabeca: '<link rel="stylesheet" href="moonshot.css">' })), ['externo']);
  assert.deepEqual(regrasDe(pagina('<p>Oi.</p>', { cabeca: '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter">' })), ['letra']);
});

test('pega: página sem lang, sem título, sem viewport e sem .pagina', () => {
  const certa = pagina('<p>Oi.</p>');
  for (const [tira, poe] of [[' lang="pt-BR"', ''], ['<title>Teste</title>', ''], ['<meta name="viewport" content="width=device-width">', ''], ['class="pagina"', 'class="bloco"']]) {
    assert.ok(certa.includes(tira));
    assert.deepEqual(regrasDe(certa.replace(tira, poe)), ['página'], tira);
  }
});

test('não acusa o que é certo', () => {
  const certos = [
    '<p>40% das 25 lojas abriram.</p>', '<p>Subiu 12%, de 50 para 56 lojas.</p>', '<p>Abriram 40% (10 de 25).</p>', '<p>Teto 85%. Meta: 60%. Bom é 75% ou mais.</p>',
    '<section class="bloco"><p class="base">Base: 25 lojas.</p><ul class="lista"><li>Abriram: 40%</li></ul></section>',
    '<p>A cor vermelho e o nome Red Bull são só texto. Item #123456.</p>', '<p>&lt;div class="nada"&gt; é texto.</p>', '<!-- <p class="nada">comentário</p> --><p>Oi.</p>',
    `<span class="estado ruim">${ic('ruim')}Passou do teto</span>`, '<p><a href="https://exemplo.com">Fonte</a></p>', '<img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" alt="Planta da loja">',
    '<ul class="lista"><li>Um<li>Dois</ul>',
  ];
  for (const c of certos) assert.deepEqual(conferir(pagina(c)), [], c);
  assert.deepEqual(conferir(pagina('<p>Oi.</p>', { estilo: css.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\s+/g, ' ') })), []);
});

test('na linha de comando: 0 quando passa, 1 quando foge, 2 quando não lê', () => {
  const d = mkdtempSync(join(tmpdir(), 'kit-')), f = join(d, 'ruim.html'), roda = (...a) => spawnSync(process.execPath, [fileURLToPath(new URL('conferir.mjs', import.meta.url)), ...a], { encoding: 'utf8' });
  try {
    writeFileSync(f, pagina('\n<p style="color:red">Oi.</p>'));
    const r = roda(f);
    assert.equal(r.status, 1); assert.match(r.stdout, /ruim\.html:\d+ {2}\[cor\]/);
    assert.equal(roda(fileURLToPath(new URL('modelo.html', import.meta.url))).status, 0);
    assert.equal(roda(join(d, 'nada.html')).status, 2); assert.equal(roda().status, 2);
  } finally { rmSync(d, { recursive: true }); }
});
