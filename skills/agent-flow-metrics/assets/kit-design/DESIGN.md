# Relatório neste design system: instrução para agente de código

Serve para gerar um relatório em HTML, num arquivo só, que abre sozinho, no claro e no escuro, no computador e no celular. O estilo é fixo. O que muda é o assunto, o nome e o símbolo do produto.

| Arquivo | Para quê |
|---|---|
| `modelo.html` | O ponto de partida. Traz tudo: estilo, ícones, script e todos os componentes, com dados inventados. |
| `moonshot.css` | As cores, a letra e uma classe por componente. Já está dentro do modelo. Não edite. |
| `conferir.mjs` | Diz onde a página foge do sistema. Sai 0 quando nada foge. |
| `conferir.test.mjs` | Prova que cada regra do conferidor pega o erro dela. |
| `simbolo-pagina.svg` | O símbolo da Moonshot Factory para colar no HTML: segue o claro e o escuro. Só vale com o nome dela. |
| `simbolo-claro.svg`, `simbolo-escuro.svg` | O mesmo símbolo, em arquivo solto, para usar fora da página. |

## 1. Como usar dentro de uma skill

1. Copie esta pasta inteira para dentro da skill, como recurso. Exemplo: `assets/kit-design/`.
2. No `SKILL.md`, escreva: "Antes de gerar o relatório, leia `assets/kit-design/DESIGN.md` inteiro."
3. A cada relatório, copie `modelo.html` para o arquivo de saída. Troque o `<title>` e tudo o que está entre `<!-- RELATÓRIO: começo` e `<!-- RELATÓRIO: fim -->`. O resto do arquivo (estilo, bloco PEÇAS, dica e script) fica igual.
4. Use só os componentes da seção 5. Apague os que o assunto não pede.
5. Rode `node conferir.mjs saida.html`. Conserte e rode de novo, até sair 0.
6. Abra a página e faça a lista da seção 11. O conferidor não vê a tela.

Se um programa monta a página, ele faz o mesmo: lê `modelo.html` e troca o que está entre as duas marcas. Todo texto que vem do dado passa por escape de `&`, `<`, `>` e `"`.

**Nome e símbolo.** Ficam em `.produto`, no topo do modelo, com o comentário `PRODUTO`. O símbolo que vem ali é da Moonshot Factory. Outro produto troca nome e símbolo e mantém o resto:
- símbolo próprio, desenhado: `<svg viewBox="..." aria-hidden="true">` com `fill="currentColor"`;
- símbolo com cor própria: `<img alt="" aria-hidden="true" src="data:image/svg+xml,...">`. É o único lugar em que entra cor de fora;
- sem símbolo: só o `<span>` com o nome.

## 2. Ordem da página: o todo, a parte, a peça

1. **Topo:** produto e abas.
2. **Abertura:** o título é a conclusão, em até duas frases. Depois, a situação e a hora da leitura.
3. **O todo:** a esteira, se o assunto tem etapas. Se não tem, `numeros` direto depois da abertura, sem título.
4. **O que espera uma pessoa:** as decisões. Sem decisão, sem bloco.
5. **As partes:** itens que abrem. Fechado, diz o estado. Aberto, mostra as peças e de onde veio o número.
6. **Limites, gráficos e tabelas,** só os que sustentam a conclusão.
7. **Rodapé:** origem do dado, hora da leitura e o que ficou fora da conta.

O que deu errado vem antes do que deu certo. Cada bloco responde a uma pergunta só. Bloco sem dado some, ou vira `vazio` se a pessoa procuraria por ele.

## 3. Cores

Use só estas variáveis. **Cor nova é proibida**, mesmo num tom parecido. O conferidor barra.

| Variável | Claro | Escuro | Papel |
|---|---|---|---|
| `--mf-pagina` | #fefefe | #0d111b | Fundo da página |
| `--mf-cartao` | #f5f1e9 | #1b212d | Fundo do cartão |
| `--mf-texto` | #0d111b | #f5f1e9 | Texto e traço. Também é o "médio" |
| `--mf-texto-fraco` | #4d5059 | #b3b3b4 | Texto de apoio |
| `--mf-fio` | #ddd7cb | #333a48 | Fio de 1px entre linhas |
| `--mf-trilho` | #cfcac0 | #3d4452 | Fundo de barra, meio da régua |
| `--mf-esteira` | #60626a | #8a8d97 | A esteira |
| `--mf-acao` | #154bb0 | #8db4f5 | Azul: marca, link, botão e "espera você" |
| `--mf-sobre-acao` | #f5f1e9 | #0d111b | Texto sobre o azul |
| `--mf-verde` | #0b5e5b | #46cbb8 | Texto "bom" |
| `--mf-verde-cheio` | #27a493 | #46cbb8 | Área "bom" |
| `--mf-laranja` | #a83a0f | #ff7a45 | Texto "ruim" |
| `--mf-laranja-cheio` | #f66129 | #ff7a45 | O teto e o que passou dele |
| `--mf-cubo-1`, `-2`, `-3` | #154bb0, #0e3788, #7fa3e2 | #5a8dea, #3a6ac8, #bcd1f7 | Só o símbolo da Moonshot |
| `--mf-g-azul` | #154bb0 | #6f9bea | Gráfico, primeira série |
| `--mf-g-grafite` | #60626a | #8a8d97 | Gráfico, segunda série |
| `--mf-g-claro` | #5f8ad6 | #3f69bd | Gráfico, terceira série |
| `--mf-g-laranja` | #e8541c | #ea622c | Gráfico: só limite |
| `--mf-g-resto` | #cfcac0 | #3d4452 | Gráfico: o que sobrou ou não entrou |

- Verde só diz "está bem". Nunca é botão nem enfeite.
- Laranja só diz limite ou "ruim". Nunca é destaque.
- Azul pede ação. Não é estado.
- O escuro segue o aparelho. Para fixar: `<html data-theme="dark">` ou `data-theme="light"`. O papel sai sempre claro.

## 4. Letra e espaço

Uma família só, Barlow, do Google Fonts, com a do aparelho como reserva. Pesos 400, 500 e 600. **Nada abaixo de 16px.** As classes já trazem a medida: não escreva tamanho.

| Tamanho/linha | Peso | Onde |
|---|---|---|
| 52/1,08 (34 no celular) | 600 | `h1`, um por página |
| 30/34 | 600 | Número grande |
| 28/34 | 600 | `h2`, título de bloco |
| 20/26 | 600 | `h3`, etapa |
| 19/25 | 600 | Título de item |
| 18/27 | 400 | Resumo |
| 17/25 | 400 | Texto, tabela |
| 16/23 | 400 | Apoio, estado, eixo de gráfico |

Nome de arquivo, comando e código: `<code>`. Sai na mesma letra, em peso 500, e quebra sozinho quando não cabe. Trecho de várias linhas: `<pre>`.

Espaço: 56 entre blocos (40 no celular), 32 dentro da esteira, 28 dentro do cartão (20 no celular), 8 do título ao cartão. Canto de 16 no cartão e 10 no botão. Traço de 2. Sem sombra e sem degradê.

## 5. Componentes

O HTML abaixo é o mínimo. Copie e troque o texto. `style=""` só leva dado: `--v`, `--teto`, `--fim`, `--agora`, `--antes`, sempre número com ponto e sem unidade.

Ícones prontos: `i-bom i-medio i-ruim i-cedo i-sem-dado i-seta i-gente i-relogio i-ler i-fazer i-provar i-entregar i-luz`. Ícone novo entra no bloco PEÇAS: `<symbol id="i-nome" viewBox="0 0 24 24">`, só traço, sem `fill` nem `stroke`.

### Topo, abas e etiqueta
Use em toda página. As abas levam a partes desta página ou a outros arquivos, de 2 a 5. Com uma parte só, tire o `nav`. A etiqueta é só para avisar que o dado é de exemplo, de teste ou parcial.
```html
<header class="topo">
  <div class="topo-linha"><div class="produto"><span>Nome do produto</span></div><span class="etiqueta">Dados de exemplo</span></div>
  <nav class="abas" aria-label="Partes"><a href="#inicio" aria-current="page">Visão geral</a><a href="#lojas">Lojas</a></nav>
</header>
```

### Abertura: título, situação e resumo
`h1` é a conclusão, não o nome do relatório. `luz` diz se está funcionando agora: `bom`, `ruim` ou `sem-dado`. Relatório que não fala de algo no ar fica só com a hora. O resumo é opcional: até três frases, quando o título não basta.
```html
<section class="abertura">
  <h1>As entregas atrasaram. Falta decidir a rota do sul.</h1>
  <p class="situacao"><span class="luz bom"><svg aria-hidden="true"><use href="#i-luz"/></svg>No ar, sem falha.</span><span>Lido em 12/03, às 9h40.</span></p>
  <div class="resumo"><p>Foram <b>40 entregas</b> na semana. <b>Nove chegaram tarde.</b></p></div>
</section>
```

### Bloco e cartão
Todo assunto é um `bloco` com `h2`. Precisa de uma frase embaixo do título? Use `bloco-topo`. Número de casos vai ali, com `class="base"`. `cartao` é para lista, item que abre e tabela. `cartao solto` é para gráfico e fatos, que não têm linha própria. Nunca ponha cartão dentro de cartão.
```html
<section class="bloco" id="lojas">
  <div class="bloco-topo"><h2>Lojas</h2><p class="base">Base: 40 entregas, de 6 a 12 de março.</p></div>
  <div class="cartao"><ul class="lista"><li>Uma linha por item.</li></ul></div>
</section>
```

### Esteira
Para etapas em ordem, de 3 a 5. Mostra quanto há em cada uma e onde uma pessoa segura. Não use para lista sem ordem. Sem ícone que sirva, escreva o número da etapa dentro de `estacao`.
```html
<section class="esteira" aria-label="Etapas"><ol>
  <li><span class="estacao"><svg class="i" aria-hidden="true"><use href="#i-ler"/></svg></span><span class="estacao-texto"><b>Receber</b><span>3 pedidos</span></span><span class="espera"><svg class="i" aria-hidden="true"><use href="#i-gente"/></svg>1 espera você</span></li>
  <li><span class="estacao">2</span><span class="estacao-texto"><b>Separar</b><span>5 pedidos</span></span></li>
  <li><span class="estacao"><svg class="i" aria-hidden="true"><use href="#i-entregar"/></svg></span><span class="estacao-texto"><b>Entregar</b><span>2 pedidos</span></span></li>
</ol></section>
```

### Decisões e botão
Só para o que uma pessoa tem de decidir, na ordem de decidir. O título começa com verbo. Diga há quanto tempo espera, se souber. O botão é um link que leva ao lugar da decisão, ou ao item da página que a explica. Sem endereço, sem botão. `botao vazado` é a segunda opção. `ir` é o link solto.
```html
<section class="bloco"><h2>Espera você</h2>
  <div class="cartao"><ul class="decisoes">
    <li><span class="item-texto"><b>Trocar a rota do sul</b><span>Corta 40 min por dia. Espera há 2 dias.</span></span><a class="botao" href="#sul">Decidir</a></li>
  </ul></div>
  <p><a class="botao vazado" href="#sul">Ver a conta</a> <a class="ir" href="#sul">Abrir o mapa</a></p>
</section>
```

### Estado
Cor, ícone e palavra, sempre os três. A classe, o ícone e a palavra dizem o mesmo. A palavra pode ser mais exata: "Melhorou", "Passou do teto".
```html
<ul class="lista">
  <li><span class="estado bom"><svg class="i" aria-hidden="true"><use href="#i-bom"/></svg>Bom</span></li>
  <li><span class="estado medio"><svg class="i" aria-hidden="true"><use href="#i-medio"/></svg>Médio</span></li>
  <li><span class="estado ruim"><svg class="i" aria-hidden="true"><use href="#i-ruim"/></svg>Ruim</span></li>
  <li><span class="estado cedo"><svg class="i" aria-hidden="true"><use href="#i-cedo"/></svg>Cedo demais</span></li>
  <li><span class="estado sem-dado"><svg class="i" aria-hidden="true"><use href="#i-sem-dado"/></svg>Sem dado</span></li>
</ul>
```
| Estado | Quando |
|---|---|
| `bom` | Dentro da meta. |
| `medio` | Ainda não chegou na meta, mas não caiu no corte do ruim. Não tem cor própria: é a tinta do texto. |
| `ruim` | Abaixo do corte, ou passou do teto. |
| `cedo` | Há dado, mas com poucos casos para dar nota. Sem uma regra sua, menos de 10. |
| `sem-dado` | Ninguém mediu. Nunca escreva zero no lugar. |

A meta (onde começa o bom) e o corte (onde começa o ruim) são escolhidos antes de olhar o dado, e escritos na página: na linha do próprio número, ou, nos itens que abrem, na frase embaixo do título do bloco. Exemplo: "Ruim: 2 defeitos graves ou mais. Médio: 1. Bom: nenhum." Sem meta, sem estado: mostre só o número.

### Item que abre
Para cada parte: projeto, loja, cliente. Fechado, tem título, uma linha de apoio e o estado. Aberto, mostra as peças (`pares`), a `medida` e a origem. Deixe aberto só o primeiro. Não esconda ali o que muda a decisão. A linha de apoio tem até 70 letras.
```html
<div class="cartao">
  <details class="abre" id="sul" open>
    <summary><span class="item-texto"><b>Rota do sul</b><span>12 entregas, 5 atrasadas.</span></span><span class="estado ruim"><svg class="i" aria-hidden="true"><use href="#i-ruim"/></svg>Ruim</span><svg class="i seta" aria-hidden="true"><use href="#i-seta"/></svg></summary>
    <div class="dentro"><div class="duas">
      <ul class="pares"><li><span>Entrega 31. Farmácia</span><span>50 min de atraso</span></li><li><span>Entrega 34. Padaria</span><span>No prazo</span></li></ul>
      <div class="medida"><span class="medida-nome">No prazo: 7 de 12</span><div class="regua" role="img" aria-label="Régua: agora em 28 de 100, antes em 45. Direita é melhor." style="--agora:28;--antes:45"><i></i><i></i><i></i></div></div>
    </div></div>
  </details>
  <details class="abre"><summary><span class="item-texto"><b>Rota do norte</b><span>28 entregas, 4 atrasadas.</span></span><span class="estado medio"><svg class="i" aria-hidden="true"><use href="#i-medio"/></svg>Médio</span><svg class="i seta" aria-hidden="true"><use href="#i-seta"/></svg></summary><div class="dentro"><p class="apoio">Nenhuma mudança pedida.</p></div></details>
</div>
```

### Régua
Mostra onde a medida está (cheio) e onde estava (vazio) entre ruim, médio e bom. Direita é sempre melhor, até quando o número menor é o melhor. Sempre três `<i>` vazios. Sem leitura anterior, tire `--antes`. Precisa ficar dentro de um cartão ou de `numeros`.

`--agora` é a posição, não o valor. Ruim vai de 0 a 33, médio de 33 a 67, bom de 67 a 100. Dentro da faixa, faça a proporção. Exemplo: médio vai de 50% a 75% e o valor é 60%. Posição = 33 + (60 − 50) ÷ (75 − 50) × 34 = 47.

### Números
Três, quatro ou seis números: com cinco sobra um buraco. Cada um tem nome, valor e uma linha que diz de quantos casos veio. Estado só se houver meta. Régua é opcional. Sem dado, o estado fica no lugar do número. Não use para um número só: ele vai no título.
```html
<div class="numeros">
  <div class="numero"><h3>No prazo</h3><div class="numero-valor"><b>78%</b><span class="estado medio"><svg class="i" aria-hidden="true"><use href="#i-medio"/></svg>Médio</span></div><p>31 de 40 entregas. Bom é 90% ou mais.</p></div>
  <div class="numero"><h3>Custo por entrega</h3><div class="numero-valor"><span class="estado sem-dado"><svg class="i" aria-hidden="true"><use href="#i-sem-dado"/></svg>Sem dado</span></div><p>O registro começa em abril.</p></div>
</div>
```

### Mostrador
Só para o que tem teto: cota, carga, orçamento. De 1 a 4. O laranja começa no teto. `--v`, `--teto` e `--fim` ficam na mesma unidade, e o texto grande repete `--v`. Teto baixo faz o laranja tomar a peça: mude o fim da escala com `--fim` = teto ÷ 0,75. Se passou do teto, ponha `estado ruim` com "Passou do teto" embaixo do nome. Fica direto na página, sem cartão.
```html
<div class="mostradores">
  <div class="mostrador" style="--v:62;--teto:85"><svg role="img" aria-label="62%, teto em 85%"><use href="#mostrador"/></svg><div class="mostrador-texto"><b>62%</b><span class="mostrador-nome">Combustível do mês</span><span>Teto 85%. Renova dia 1º.</span></div></div>
  <div class="mostrador" style="--v:18;--teto:30;--fim:40"><svg role="img" aria-label="18 multas, teto em 30"><use href="#mostrador"/></svg><div class="mostrador-texto"><b>18</b><span class="mostrador-nome">Multas</span><span>Teto 30 no ano.</span></div></div>
</div>
```

### Lista, linha e trilho
`lista` é uma linha por item. `linha` põe nome e valor nas pontas. `trilho` mostra andamento, para lista de cinco ou mais. Até quatro limites, prefira o mostrador.
```html
<div class="cartao"><ul class="lista">
  <li><p class="linha"><b>Carro 1</b><span>62% do mês</span></p><div class="trilho" role="img" aria-label="62% do mês" style="--v:62"></div><p class="apoio">Teto 85%.</p></li>
</ul></div>
```

### Fatos
Para o que não é medida: regra, versão, responsável. Nome fraco, resposta forte.
```html
<div class="cartao solto"><dl class="fatos"><div><dt>Quem aprova a rota</dt><dd>Uma pessoa</dd></div><div><dt>Tempo máximo parado</dt><dd>60 min</dd></div></dl></div>
```

### Aviso e vazio
`aviso` diz que falta uma parte do dado e o que vale no lugar. No máximo um por página, logo antes do que ele afeta. `vazio` ocupa o lugar de um bloco que ainda não tem dado e diz quando terá.
```html
<p class="aviso"><svg class="i" aria-hidden="true"><use href="#i-relogio"/></svg><span>Carro 3: sem leitura das 3h às 5h. Vale a de 2h58.</span></p>
<div class="vazio"><h3>Ainda não há custo</h3><p class="apoio">O registro começa em 1º de abril.</p></div>
```

### Tabela
Para comparar itens em duas ou mais colunas. Número à direita, com `num`. O primeiro campo da linha é `<th scope="row">`. Todo `<td>` repete o nome da coluna em `data-r`: no celular o cabeçalho some. Até 5 colunas. Mais de 15 linhas vão num item que abre.
```html
<div class="cartao"><table class="tabela">
  <thead><tr><th scope="col">Carro</th><th scope="col">Rota</th><th scope="col" class="num">Entregas</th></tr></thead>
  <tbody><tr><th scope="row">Carro 1</th><td data-r="Rota">Norte</td><td class="num" data-r="Entregas">28</td></tr></tbody>
</table></div>
```

### Rodapé
Sempre. Origem, hora e o que ficou de fora.
```html
<footer class="rodape"><p>Lido do registro de entregas em 12/03, às 9h40.</p><p>Fora da conta: 3 entregas canceladas.</p></footer>
```

## 6. Gráficos

Escolha pela pergunta. Um gráfico responde a uma. Se dois números bastam, escreva os dois.

| Pergunta | Componente |
|---|---|
| Quem tem mais? | `barras`, da maior para a menor. Etapas ficam na ordem delas. |
| Como foi no tempo? | `colunas`, até 14. O primeiro dia fica à esquerda. |
| De que é feito o total? | `faixa` com `partes`, até 5 partes. Junte o resto em `s-resto`. |
| Quanto falta para o teto? | `mostrador` ou `trilho` |
| Está bom? | `regua` |

- Pizza, rosca, 3D, dois eixos, linha e mapa não existem aqui. Série longa no tempo: some por semana até caber em 14 colunas.
- A cor segue a coisa, não a posição. A mesma coisa tem a mesma cor em todos os gráficos.
- Ordem das séries: `s-azul`, `s-grafite`, `s-claro`. `s-laranja` só para limite. `s-resto` para o que sobrou. Uma série só usa `s-azul`, sem legenda.
- Com pessoa e máquina no mesmo gráfico: pessoa é azul, máquina é grafite, programa é azul claro.
- Todo gráfico mostra o valor escrito. Duas séries ou mais pedem `legenda`.
- `--v` é de 0 a 100: valor ÷ maior × 100. Percentual fica na própria escala: 87% é `--v:87`. Na coluna empilhada, o maior é a soma mais alta. Na faixa, `--v` é a parte do total. `--teto` na lista de barras risca a linha tracejada, na mesma conta.
- Dia sem nada fica com a `pilha` vazia. Não pule o dia.
- `data-dica` mostra o detalhe ao apontar. No celular e no papel ela não aparece. Então todo número da dica está escrito também no mesmo bloco: na linha, na legenda ou em "Ver em tabela", um item que abre logo abaixo do gráfico. Em `li`, ponha `tabindex="0"`.

```html
<div class="cartao solto"><figure class="grafico">
  <div class="legenda"><span><i class="chave s-azul"></i>Dentro do teto</span><span><i class="chave s-laranja"></i>Passou do teto</span><span><i class="chave teto"></i>Teto: 40 min</span></div>
  <ul class="barras" style="--teto:80">
    <li tabindex="0" data-dica="Sul: 50 min, passou do teto de 40 min"><span>Sul</span><span class="barra"><i class="s-laranja" style="--v:100"></i></span><b>50 min</b></li>
    <li tabindex="0" data-dica="Norte: 20 min, teto de 40 min"><span>Norte</span><span class="barra"><i class="s-azul" style="--v:40"></i></span><b>20 min</b></li>
  </ul>
</figure></div>
<div class="cartao solto"><figure class="grafico">
  <div class="legenda"><span><i class="chave s-azul"></i>No prazo</span><span><i class="chave s-resto"></i>Atrasada</span></div>
  <ol class="colunas">
    <li tabindex="0" data-dica="6 de março: 6 no prazo, 2 atrasadas"><span class="pilha"><b>8</b><i class="s-resto" style="--v:25"></i><i class="s-azul" style="--v:75"></i></span><span>6</span></li>
    <li tabindex="0" data-dica="7 de março: nenhuma entrega"><span class="pilha"></span><span>7</span></li>
  </ol>
</figure></div>
<div class="cartao"><details class="abre"><summary><span class="item-texto"><b>Ver em tabela</b></span><svg class="i seta" aria-hidden="true"><use href="#i-seta"/></svg></summary><div class="dentro"><table class="tabela">
  <thead><tr><th scope="col">Dia</th><th scope="col" class="num">No prazo</th><th scope="col" class="num">Atrasadas</th></tr></thead>
  <tbody><tr><th scope="row">6 de março</th><td class="num" data-r="No prazo">6</td><td class="num" data-r="Atrasadas">2</td></tr></tbody>
</table></div></details></div>
<div class="cartao solto"><figure class="grafico">
  <div class="faixa" role="img" aria-label="Na rua: 70%. Na fila: 30%."><i class="s-azul" style="--v:70" data-dica="Na rua: 14 h de 20 h"></i><i class="s-grafite" style="--v:30" data-dica="Na fila: 6 h de 20 h"></i></div>
  <ul class="partes">
    <li><i class="chave s-azul"></i><span>Na rua</span><b>70%</b><span class="apoio">14 h de 20 h.</span></li>
    <li><i class="chave s-grafite"></i><span>Na fila</span><b>30%</b><span class="apoio">6 h de 20 h.</span></li>
  </ul>
</figure></div>
```

## 7. Celular

Abaixo de 640 de largura o CSS muda sozinho: a esteira fica de pé, a tabela vira ficha, os números empilham. Não escreva versão separada. Você só cuida do texto: nome de aba com uma palavra, cinco no máximo; `estado` com até duas palavras; botão com uma palavra. Nada pode rolar de lado.

## 8. Acessibilidade

- Cor nunca anda sozinha: tem palavra ao lado.
- Desenho com dado: `role="img"` e `aria-label` com o que ele diz. Ícone ao lado da palavra: `aria-hidden="true"`.
- Toque de 44 no mínimo. Botão, aba e item que abre já têm. Link dentro de lista usa `ir`.
- Títulos na ordem: `h1`, `h2`, `h3`. Um `h1` só.
- `lang` certo no `<html>`.

## 9. Voz do texto

Frase curta, palavra comum, voz ativa. Diga quem fez o quê. A conclusão vem primeiro.

| Assim | Assim não |
|---|---|
| O teste reprovou. O agente vai tentar de novo. | Ocorreu um erro inesperado no processo. |
| Nove de 40 entregas chegaram tarde. | Performance de entrega aquém do esperado. |
| 78%: 31 de 40 entregas. | 78% de eficiência. |
| Sem dado. O registro começa em abril. | 0 (ou N/A, ou um traço) |
| Cedo demais: só 3 casos. | 100% de sucesso! |
| Trocar a rota do sul | Avaliar oportunidades de otimização |

- Percentual sempre com a conta: "7 de 16" no mesmo componente, ou `class="base"` no topo do bloco.
- Não arredonde para o lado bonito. Não troque "não sei" por zero.
- Vírgula no decimal, ponto no milhar: 1.250,5. Espaço que não quebra entre número e unidade: `26&nbsp;min`.
- Data e hora da leitura sempre visíveis.
- Sem ponto de exclamação, emoji, sigla sem explicação ou texto que elogia o próprio relatório.

## 10. O que nunca fazer

- Cor, tamanho de letra, sombra, degradê ou classe que não está aqui.
- Editar `moonshot.css`, juntar outro `<style>` ou escrever CSS em `style=""`.
- Biblioteca, imagem de fora, script de fora ou busca de dado ao abrir. De fora, só a letra.
- Cartão dentro de cartão. Título de bloco dentro de cartão.
- Verde em botão. Laranja para chamar atenção. Estado só pela cor.
- Usar o símbolo da Moonshot em outro produto.
- Deixar texto do modelo ("Frete Simples", "Dados de exemplo") num relatório de verdade.
- Inventar dado para encher um componente. Tire o componente.

Falta um componente? Use o mais próximo da seção 5. Se nenhum serve, escreva em texto e tabela, e diga a quem pediu o que faltou. Não crie um.

## 11. Conferência final

1. `node conferir.mjs saida.html` sai 0.
2. A página abre direto do disco, sem servidor.
3. Em 1280 e em 390 de largura, nada rola de lado: `document.documentElement.scrollWidth` é igual à largura.
4. No claro e no escuro, dá para ler tudo.
5. O título diz a conclusão. Quem lê só ele sabe o que houve.
6. Cada número da página bate com a fonte. As somas fecham. O mesmo número é igual em todos os lugares.
7. Cada estado segue a meta escrita. Cada percentual tem a conta.
8. Todo botão e toda aba levam ao lugar certo. Todo item abre.
9. O nome e o símbolo são do seu produto. Não sobrou nada do modelo.
10. Imprima em PDF: tudo aberto, claro, sem linha cortada no meio.
