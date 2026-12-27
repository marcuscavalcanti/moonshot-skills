"""Render the immutable kit shell, with escaped content and no project code."""

import html
import re
import subprocess

from common import KIT, check, digest, read

HASH = "98acc2433b5fc4e69f1446b3e49e3285f764a7ed83176bd34430477cb814abdc"
START = '<!-- RELATÓRIO: começo. Troque daqui até "RELATÓRIO: fim". O resto do arquivo não muda. -->'
END = "<!-- RELATÓRIO: fim -->"


def esc(s):
    t = str(s)
    check(
        not re.search(r"moonshot|frete simples|dados de exemplo", t, re.IGNORECASE),
        "Reserved brand or placeholder",
    )
    return re.sub(r"(\d) (min|s|h|ms|USD)\b", r"\1&nbsp;\2", html.escape(t, quote=True))


def chapters(b):
    if b.get("bars"):
        title, base, rows = b["bars"]
        yield dict(title=title, base=base, bars=rows)
    if b.get("table"):
        title, base, columns, rows = b["table"]
        yield dict(title=title, base=base, columns=columns, rows=rows)
    yield from b.get("chapters", [])


def render(b):
    raw = read(KIT / "modelo.html")
    check(digest(raw) == HASH, "Template revision mismatch")
    raw = raw.decode()
    start = raw.index(START) + len(START)
    prefix = raw[:start]
    prefix = (
        prefix[: prefix.index("<title>") + 7]
        + esc(b["product"])
        + " · "
        + esc(b["title"])
        + prefix[prefix.index("</title>") :]
    )
    tail = raw[raw.index(END, start) :]
    labels = b["labels"]

    def label_text(k):
        return esc(labels[k])

    check(
        len(b["cards"]) in (3, 4, 6) and len(b["details"]) >= 2,
        "Check required report sections",
    )
    body = []
    emit = body.append
    emit(f'<div class="pagina" id="inicio" lang="{esc(b["lang"])}">')
    emit(
        f'<header class="topo"><div class="topo-linha"><div class="produto"><span>{esc(b["product"])}</span></div><span class="etiqueta">{esc(b["label"])}</span></div>'
    )
    emit(
        f'<nav class="abas" aria-label="{label_text("nav")}"><a href="#inicio" aria-current="page">{label_text("overview")}</a>'
    )
    for key in (
        "decision",
        "evidence",
        *(["study"] if any(c.get("study") for c in b.get("chapters", [])) else []),
        "limits",
    ):
        emit(f'<a href="#{key}">{label_text(key)}</a>')
    emit("</nav></header>")
    emit(
        f'<section class="abertura"><h1>{esc(b["title"])}</h1><p class="situacao"><span>{esc(b["situation"])}</span><span>{esc(b["time"])}</span></p></section>'
    )
    emit('<div class="numeros">')
    for name, val, note in b["cards"]:
        shown = (
            f"<b>{esc(val)}</b>"
            if val is not None
            else f'<span class="estado sem-dado"><svg class="i" aria-hidden="true"><use href="#i-sem-dado"/></svg>{label_text("missing")}</span>'
        )
        emit(
            f'<div class="numero"><h3>{esc(name)}</h3><div class="numero-valor">{shown}</div><p>{esc(note)}</p></div>'
        )
    emit("</div>")
    act = b["action"]
    emit(
        f'<section class="bloco" id="decision"><h2>{label_text("next")}</h2><div class="cartao"><ul class="decisoes">'
    )
    emit(
        f'<li><span class="item-texto"><b>{esc(act["change"])}</b><span>{esc(act["hypothesis"])}</span></span><a class="botao" href="#trial">{label_text("inspect")}</a></li></ul></div></section>'
    )
    emit(
        f'<section class="bloco" id="evidence"><h2>{label_text("findings")}</h2><div class="cartao">'
    )
    details = [
        *b["details"],
        [
            labels["trial"],
            act["measure"],
            *[labels[x] + " · " + act[x] for x in ("guardrail", "stop", "rollback")],
        ],
    ]
    for i, (title, sub, *paragraphs) in enumerate(details):
        key = "trial" if i == len(details) - 1 else "item-" + str(i)
        op = " open" if i == 0 else ""
        emit(
            f'<details class="abre" id="{key}"{op}><summary><span class="item-texto"><b>{esc(title)}</b><span>{esc(sub)}</span></span><svg class="i seta" aria-hidden="true"><use href="#i-seta"/></svg></summary><div class="dentro">'
        )
        for p in paragraphs:
            emit(f'<p class="apoio">{esc(p)}</p>')
        emit("</div></details>")
    emit("</div></section>")
    for chapter in chapters(b):
        anchor = ' id="study"' if chapter.get("study") else ""
        title = chapter["title"]
        base = chapter["base"]
        emit(
            f'<section class="bloco"{anchor}><div class="bloco-topo"><h2>{esc(title)}</h2><p class="base">{esc(base)}</p></div>'
        )
        if chapter.get("bars"):
            rows = chapter["bars"]
            maxval = max(row[1] for row in rows)
            check(0 < maxval and len(rows) <= 12, "Invalid bars")
            emit(
                '<div class="cartao solto"><figure class="grafico"><ul class="barras">'
            )
            for name, v, label in rows:
                check(0 <= v <= maxval, "Invalid bar")
                emit(
                    f'<li tabindex="0" data-dica="{esc(name)} · {esc(label)}"><span>{esc(name)}</span><span class="barra"><i class="s-azul" style="--v:{100 * v / maxval:.4f}"></i></span><b>{esc(label)}</b></li>'
                )
            emit("</ul></figure></div>")
        elif chapter.get("rows"):
            cols, rows = chapter["columns"], chapter["rows"]
            check(2 <= len(cols) <= 5 and 1 <= len(rows) <= 15, "Table too large")
            emit('<div class="cartao"><table class="tabela"><thead><tr>')
            num = ' class="num"'
            for i, c in enumerate(cols):
                emit(f'<th scope="col"{num if i else ""}>{esc(c)}</th>')
            emit("</tr></thead><tbody>")
            for row in rows:
                check(len(row) == len(cols), "Table is not rectangular")
                emit(f'<tr><th scope="row">{esc(row[0])}</th>')
                for c, v in zip(cols[1:], row[1:]):
                    emit(
                        f'<td class="num" data-r="{esc(c)}">{esc(v) if v is not None else label_text("missing")}</td>'
                    )
                emit("</tr>")
            emit("</tbody></table></div>")
        if chapter.get("notes"):
            emit('<div class="resumo">')
            for line in chapter["notes"]:
                emit(f"<p>{esc(line)}</p>")
            emit("</div>")
        emit("</section>")
    emit(f'<section class="bloco" id="limits"><h2>{label_text("boundary")}</h2>')
    if b.get("checks"):
        emit('<div class="cartao"><ul class="lista">')
        for name, text in b["checks"]:
            emit(
                f'<li><span class="item-texto"><b>{esc(name)}</b><span>{esc(text)}</span></span></li>'
            )
        emit("</ul></div>")
    emit('<div class="resumo">')
    for p in b["limits"]:
        emit(f"<p>{esc(p)}</p>")
    emit(
        f'</div></section><footer class="rodape"><p>{esc(b["source"])}</p><p>{esc(b["time"])} · {esc(b["excluded"])}</p></footer></div>'
    )
    return prefix + "\n" + "\n".join(body) + "\n" + tail


def markdown(b):
    labels = b["labels"]
    lines = [f"# {b['product']} · {b['title']}", b["time"], b["situation"]]
    for k, v, note in b["cards"]:
        lines.append(f"**{k}** · {labels['missing'] if v is None else v}  \n{note}")
    lines.append("## " + labels["next"])
    lines.extend(
        [
            labels[k] + " · " + b["action"][k]
            for k in (
                "change",
                "hypothesis",
                "measure",
                "guardrail",
                "stop",
                "rollback",
            )
        ]
    )
    for h, *parts in b["details"]:
        lines.extend(["## " + h, *parts])
    for ch in chapters(b):
        lines.extend(["## " + ch["title"], ch["base"]])
        if ch.get("bars"):
            lines.extend(f"{name} · {label}" for name, _, label in ch["bars"])
        if ch.get("rows"):
            lines.extend(
                " · ".join(str(v) if v is not None else labels["missing"] for v in row)
                for row in [ch["columns"], *ch["rows"]]
            )
        lines.extend(ch.get("notes", []))
    lines.append("## " + labels["boundary"])
    lines.extend(f"**{name}** · {body}" for name, body in b.get("checks", []))
    lines.extend([*b["limits"], b["source"], b["excluded"]])
    return "\n\n".join(lines) + "\n"


def verify(path):
    p = subprocess.run(
        ["node", "assets/kit-design/conferir.mjs", str(path.resolve())],
        cwd=KIT.parent.parent,
        text=True,
        capture_output=True,
        timeout=45,
    )
    msg = p.stdout + p.stderr
    check(p.returncode == 0, "Design check failed\n" + msg[:850])
    return msg.replace(str(path.resolve()), path.name) + f"\nexit {p.returncode}\n"
