#!/usr/bin/env python3
"""Valida a prova gerada ANTES de entregar.

Uso:
    python3 validar_prova.py prova_aluno.pdf prova_layout.json [--gabarito prova_gabarito.json]

Confere, página por página, renderizando o PDF a 150 dpi:
  - o QR decodifica e traz prova, escola, nº de questões e página certos;
  - os 4 quadrados de canto do cartão são encontrados;
  - todos os quadrados de marcação estão vazios (versão do aluno);
  - cada questão aparece exatamente uma vez no cartão, sem buracos;
  - as fontes estão incorporadas e o PDF não contém a palavra "gabarito";
  - o gabarito (se dado) tem uma letra A–D por questão.
Sai com código 0 se tudo passou e 1 se algo falhou.
Não substitui a revisão visual do cabeçalho: compare-o com o original.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

from pypdf import PdfReader

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ler_cartao  # noqa: E402


def fontes_incorporadas(pdf):
    faltando = set()
    for pg in PdfReader(pdf).pages:
        fontes = (pg.get("/Resources") or {}).get("/Font") or {}
        for ref in fontes.values():
            f = ref.get_object()
            desc = f.get("/FontDescriptor")
            if desc is None and "/DescendantFonts" in f:
                desc = f["/DescendantFonts"][0].get_object().get("/FontDescriptor")
            desc = desc.get_object() if desc is not None else None
            if not desc or not any(k in desc for k in ("/FontFile", "/FontFile2", "/FontFile3")):
                faltando.add(str(f.get("/BaseFont")))
    return sorted(faltando)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf")
    ap.add_argument("layout")
    ap.add_argument("--gabarito")
    a = ap.parse_args()
    layout = json.load(open(a.layout, encoding="utf-8"))
    falhas, ok = [], []

    if not shutil.which("pdftoppm"):
        sys.exit("pdftoppm não encontrado (instale poppler-utils).")
    n_pag = len(PdfReader(a.pdf).pages)
    if n_pag != layout["paginas"]:
        falhas.append(f"PDF tem {n_pag} páginas; o layout diz {layout['paginas']}.")

    texto = " ".join((p.extract_text() or "") for p in PdfReader(a.pdf).pages).lower()
    if "gabarito" in texto:
        falhas.append("A palavra 'gabarito' aparece na prova do aluno.")

    sem_fonte = fontes_incorporadas(a.pdf)
    if sem_fonte:
        falhas.append(f"Fontes não incorporadas: {', '.join(sem_fonte)}")
    else:
        ok.append("fontes incorporadas")

    vistas = []
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdftoppm", "-r", "150", "-png", a.pdf, os.path.join(tmp, "p")], check=True)
        imgs = sorted(f for f in os.listdir(tmp) if f.endswith(".png"))
        for i, nome in enumerate(imgs, 1):
            r = ler_cartao.processar(os.path.join(tmp, nome), layout)
            if r.get("erro"):
                falhas.append(f"Página {i}: {r['erro']}")
                continue
            if r.get("pagina") != i:
                falhas.append(f"Página {i}: QR diz página {r.get('pagina')}.")
            q = r.get("qr") or {}
            if q.get("paginas") != layout["paginas"] or q.get("disciplina") != "História":
                falhas.append(f"Página {i}: metadados do QR incompletos: {q}")
            proibidos = {"nome", "aluno", "nota", "gabarito", "respostas", "correta"} & set(q)
            if proibidos:
                falhas.append(f"Página {i}: QR contém dados que não podem estar nele: {proibidos}")
            for n, l in r["leituras"].items():
                vistas.append(n)
                if l["leitura"] != "sem marcação":
                    falhas.append(f"Página {i}, questão {n:02d}: quadrado não está vazio ({l['preenchimento']}).")
            ok.append(f"página {i}: QR lido, cartão localizado, {len(r['leituras'])} questões vazias")

    esperadas = list(range(1, layout["questoes"] + 1))
    if sorted(vistas) != esperadas:
        dup = sorted({n for n in vistas if vistas.count(n) > 1})
        falt = sorted(set(esperadas) - set(vistas))
        falhas.append(f"Numeração do cartão errada. Duplicadas: {dup}; faltando: {falt}.")
    else:
        ok.append(f"cartão com questões 01 a {layout['questoes']:02d}, cada uma uma única vez")

    if a.gabarito:
        g = json.load(open(a.gabarito, encoding="utf-8"))
        if g.get("prova_id") != layout["prova_id"]:
            falhas.append("Gabarito de outra prova.")
        elif len(g["respostas"]) != layout["questoes"] or any(x not in "ABCD" for x in g["respostas"]):
            falhas.append("Gabarito não tem uma letra A–D por questão.")
        else:
            ok.append("gabarito confere com o nº de questões")

    for o in ok:
        print("OK    ", o)
    for f in falhas:
        print("FALHA ", f)
    print("\nResultado:", "APROVADA" if not falhas else "REPROVADA — corrija e valide de novo")
    print("Lembrete: compare o cabeçalho com o arquivo original; este script não faz isso.")
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
