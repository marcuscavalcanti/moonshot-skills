"""Render the immutable kit shell, with escaped content and no project code."""

from collections import Counter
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
    # With charts on the page, the finding opens it and the remaining records follow them.
    lead = 1 if b.get("charts_first") else len(details)

    def disclose(i):
        title, sub, *paragraphs = details[i]
        key = "trial" if i == len(details) - 1 else "item-" + str(i)
        op = " open" if i == 0 else ""
        emit(
            f'<details class="abre" id="{key}"{op}><summary><span class="item-texto"><b>{esc(title)}</b><span>{esc(sub)}</span></span><svg class="i seta" aria-hidden="true"><use href="#i-seta"/></svg></summary><div class="dentro">'
        )
        for p in paragraphs:
            emit(f'<p class="apoio">{esc(p)}</p>')
        emit("</div></details>")

    for i in range(lead):
        disclose(i)
    emit("</div></section>")
    for chapter in chapters(b):
        anchor = ' id="study"' if chapter.get("study") else ""
        title = chapter["title"]
        base = chapter["base"]
        emit(
            f'<section class="bloco"{anchor}><div class="bloco-topo"><h2>{esc(title)}</h2><p class="base">{esc(base)}</p></div>'
        )
        if chapter.get("strip"):
            parts = chapter["strip"]
            check(
                len(parts) <= 5 and abs(sum(p[1] for p in parts) - 100) < 0.01,
                "Invalid parts",
            )
            said = " ".join(f"{name}: {share}." for name, _, share, *_ in parts)
            emit(
                f'<div class="cartao solto"><figure class="grafico"><div class="faixa" role="img" aria-label="{esc(said)}">'
            )
            for name, v, share, amount, color in parts:
                check(color in ("azul", "grafite", "claro", "resto"), "Unknown colour")
                emit(
                    f'<i class="s-{color}" style="--v:{v:.4f}" data-dica="{esc(name)} · {esc(amount)}"></i>'
                )
            emit('</div><ul class="partes">')
            for name, _, share, amount, color in parts:
                emit(
                    f'<li><i class="chave s-{color}"></i><span>{esc(name)}</span><b>{esc(share)}</b><span class="apoio">{esc(amount)}</span></li>'
                )
            emit("</ul></figure></div>")
        if chapter.get("bars"):
            rows = chapter["bars"]
            scale = chapter.get("scale") or max(row[1] for row in rows)
            check(0 < scale and len(rows) <= 12, "Invalid bars")
            emit(
                '<div class="cartao solto"><figure class="grafico"><ul class="barras">'
            )
            for name, v, label in rows:
                check(0 <= v <= scale, "Invalid bar")
                # Nothing is drawn for zero. The stylesheet would still show a sliver.
                bar = (
                    f'<i class="s-azul" style="--v:{100 * v / scale:.4f}"></i>'
                    if v
                    else ""
                )
                emit(
                    f'<li tabindex="0" data-dica="{esc(name)} · {esc(label)}"><span>{esc(name)}</span><span class="barra">{bar}</span><b>{esc(label)}</b></li>'
                )
            emit("</ul></figure></div>")
        if chapter.get("rows"):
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
    if lead < len(details):
        emit(
            f'<section class="bloco"><h2>{label_text("records")}</h2><div class="cartao">'
        )
        for i in range(lead, len(details)):
            disclose(i)
        emit("</div></section>")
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
        drawn = figure(ch, False, 200)
        if drawn:
            lines.append("\n".join(["```text", *drawn, "```"]))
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


FILLS = {"azul": "█", "grafite": "▓", "claro": "▒", "resto": "░"}
PLAIN = {"azul": "#", "grafite": "=", "claro": "-", "resto": "."}


def figure(chapter, plain, room=34):
    """The charts of one section as fixed-width text. Long names are cut to `room`."""
    fills = PLAIN if plain else FILLS
    names = {r[0] for k in ("strip", "bars") for r in chapter.get(k) or ()}
    short = {n: n[:room] for n in names}
    if len(set(short.values())) < len(names):
        # Names that begin alike usually differ at the end.
        short = {
            n: n if len(n) <= room else n[: room - 10] + ".." + n[-8:] for n in names
        }
        # Two names that still look the same stay whole.
        seen = Counter(short.values())
        short = {n: s if seen[s] == 1 else n for n, s in short.items()}
    lines = []
    if chapter.get("strip"):
        parts = chapter["strip"]
        # Largest remainders keep the drawn parts adding up to the whole bar.
        cells = [int(p[1] * 0.6) for p in parts]
        order = sorted(range(len(parts)), key=lambda i: cells[i] - parts[i][1] * 0.6)
        for i in order[: 60 - sum(cells)]:
            cells[i] += 1
        lines.append("".join(fills[p[4]] * n for p, n in zip(parts, cells)))
        lines += [
            f"{fills[color]} {short[name]:<{min(room, 34)}} {share:>7}  {amount}"
            for name, _, share, amount, color in parts
        ]
    if chapter.get("bars"):
        rows = chapter["bars"]
        scale = chapter.get("scale") or max(r[1] for r in rows)
        if lines:
            lines.append("")
        wide = min(room, max(len(r[0]) for r in rows))
        for name, v, label in rows:
            width = max(1, round(16 * v / scale)) if v else 0
            lines.append(f"{short[name]:<{wide}} {fills['azul'] * width:<16} {label}")
    return lines


def terminal(b, page, plain=False, limit=7500):
    """The report as short Markdown for a chat or a terminal. Same numbers, no rounding."""
    labels = b["labels"]

    def shown(v):
        return labels["missing"] if v is None else str(v).replace("|", "/")

    head = [f"# {b['product']} · {b['title']}", f"{b['time']} · {b['situation']}"]
    head.append(
        "\n".join(
            [
                "| " + " | ".join(str(c[0]) for c in b["cards"]) + " |",
                "|" + " --- |" * len(b["cards"]),
                "| " + " | ".join(f"**{shown(c[1])}**" for c in b["cards"]) + " |",
            ]
        )
    )
    title, *said = b["details"][0]
    head.append("\n".join([f"**{title}**", *(f"- {x}" for x in said)]))
    foot = [
        f"**{labels['next']}** · {b['action']['change']}. {b['action']['hypothesis']}"
    ]
    foot.append("\n".join(f"- {x}" for x in b["limits"]))
    foot.append(f"HTML · {page}")
    # Only the finding is printed from the records. The reader must know about the rest.
    body, left = [], len(b["details"]) - 1 + bool(b.get("checks"))
    room = limit - 80 - len("\n\n".join(head + foot).encode())
    for ch in chapters(b):
        part = [f"## {ch['title']}", ch["base"]]
        drawn = figure(ch, plain)
        if drawn:
            part.append("\n".join(["```text", *drawn, "```"]))
        if ch.get("rows"):
            rows = [ch["columns"], *ch["rows"]]
            lines = ["| " + " | ".join(map(shown, r)) + " |" for r in rows]
            lines.insert(1, "| --- |" + " ---: |" * (len(ch["columns"]) - 1))
            part.append("\n".join(lines))
        if ch.get("notes"):
            part.append("\n".join(f"- {x}" for x in ch["notes"]))
        text = "\n\n".join(part)
        # Products cut long output without warning. Leave whole sections out and say so.
        if len(text.encode()) + 2 > room:
            left += 1
            continue
        room -= len(text.encode()) + 2
        body.append(text)
    if left:
        body.append(f"{labels['left']} · {left}")
    text = "\n\n".join(head + body + foot) + "\n"
    # A terminal obeys control characters. None belongs in a report.
    return "".join(c for c in text if c == "\n" or c.isprintable())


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
