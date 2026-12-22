#!/usr/bin/env python3
"""Leitura ASSISTIDA do cartão de respostas a partir de fotos ou escaneamentos.

Uso:
    python3 ler_cartao.py prova_layout.json foto1.jpg [foto2.jpg ... | pasta/ | escaneado.pdf]
                          [--gabarito prova_gabarito.json] [--saida pasta]
                          [--pagina N]   # só se o QR estiver ilegível e a página for certa

Entradas: fotos (jpg, png, webp...), uma pasta com as fotos (ex.: baixadas do
WhatsApp) ou o PDF da copiadora/scanner (cada página vira uma imagem a 200 dpi).
Com --saida grava leitura.json, resultado.csv (abre no Excel / Planilhas) e as
imagens de conferência. Sai com código 1 se alguma foto não pôde ser lida.

O script NÃO é corretor automático. Ele:
  1. decodifica o QR e confere prova, escola, versão e página;
  2. localiza os 4 quadrados pretos dos cantos do cartão e endireita a imagem;
  3. mede o preenchimento de cada quadrado e classifica cada questão como
     clara, sem marcação, múltipla marcação ou ambígua;
  4. salva uma imagem de conferência (*_conferencia.png) para revisão visual.
Toda leitura que não for "clara" vai para revisão humana; nunca vira acerto
ou erro em silêncio. Sem gabarito, só transcreve.
"""
import argparse
import csv
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile

import cv2
import numpy as np

try:
    import zxingcpp
except ImportError:  # o QR fica "ilegível" e o usuário decide
    zxingcpp = None

PX_MM = 10.0            # resolução da imagem endireitada
LIMIAR_MARCA = 0.40     # fração escura acima disto: marcado
LIMIAR_DUVIDA = 0.15    # entre DUVIDA e MARCA: ambíguo
MARGEM_INTERNA = 0.9    # mm ignorados junto ao contorno do quadrado


NOMES_QR = {"s": "schema", "id": "prova_id", "e": "escola_id", "d": "disciplina", "v": "versao",
            "q": "questoes", "a": "alternativas", "p": "pagina", "n": "paginas"}


def expandir_qr(d):
    d = {NOMES_QR.get(k, k): v for k, v in d.items()}
    if d.get("schema") == "hp1":
        d["schema"] = "historia-prova-v1"
    if isinstance(d.get("alternativas"), str):
        d["alternativas"] = list(d["alternativas"])
    return d


def _variantes(cinza):
    yield cinza
    clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(cinza)
    yield clahe
    yield cv2.adaptiveThreshold(cv2.GaussianBlur(cinza, (3, 3), 0), 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                cv2.THRESH_BINARY, 41, 8)
    nitida = cv2.addWeighted(clahe, 1.8, cv2.GaussianBlur(clahe, (0, 0), 2), -0.8, 0)
    yield nitida


def ler_qr(img):
    """Devolve (dados, giro): giro é o ângulo do QR na foto, arredondado para
    0, 90, 180 ou 270 graus (sentido horário). Sem QR: (None, None)."""
    if zxingcpp is None:
        return None, None
    for escala in (1.0, 1.5, 2.0, 0.6):
        base = img if escala == 1.0 else cv2.resize(img, None, fx=escala, fy=escala, interpolation=cv2.INTER_CUBIC)
        for im in _variantes(base):
            for r in zxingcpp.read_barcodes(im, formats=zxingcpp.BarcodeFormat.QRCode, try_rotate=True):
                giro = int(round(getattr(r, "rotation", 0) / 90.0)) % 4 * 90
                try:
                    return expandir_qr(json.loads(r.text)), giro
                except ValueError:
                    return {"_texto": r.text}, giro
    return None, None


# Gira a foto de volta para a posição em pé, a partir do ângulo do QR.
DESFAZER_GIRO = {90: cv2.ROTATE_90_COUNTERCLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_CLOCKWISE}


def normalizar_luz(cinza):
    """Divide pela iluminação de fundo estimada: tira sombra e gradiente de luz."""
    k = max(15, (min(cinza.shape) // 20) | 1)
    fundo = cv2.morphologyEx(cinza, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (k, k)))
    fundo = cv2.GaussianBlur(fundo, (0, 0), k / 3)
    norm = cv2.divide(cinza, fundo, scale=255)
    return cv2.GaussianBlur(norm, (3, 3), 0)


def candidatos_fiduciais(cinza):
    h, w = cinza.shape
    norm = normalizar_luz(cinza)
    _, bin_ = cv2.threshold(norm, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    conts, _ = cv2.findContours(bin_, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    area_min = (min(h, w) * 0.006) ** 2
    area_max = (min(h, w) * 0.06) ** 2
    cands = []
    for c in conts:
        a = cv2.contourArea(c)
        if not (area_min < a < area_max):
            continue
        x, y, bw, bh = cv2.boundingRect(c)
        if not (0.6 < bw / bh < 1.6):
            continue
        hull = cv2.convexHull(c)
        if a / max(cv2.contourArea(hull), 1) < 0.9:
            continue
        mask = np.zeros_like(bin_)
        cv2.drawContours(mask, [c], -1, 255, -1)
        if cv2.mean(bin_, mask=mask)[0] / 255 < 0.85:   # tem de ser cheio, não contorno
            continue
        m = cv2.moments(c)
        cands.append((m["m10"] / m["m00"], m["m01"] / m["m00"], a))
    return cands


def ordenar(pts):
    pts = np.array(pts, dtype=np.float32)
    s, d = pts.sum(1), np.diff(pts, axis=1).ravel()
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]], dtype=np.float32)


def achar_fiduciais(cinza, ref_mm):
    """Escolhe os 4 candidatos que melhor formam o retângulo esperado."""
    cands = candidatos_fiduciais(cinza)
    if len(cands) < 4:
        return None, len(cands)
    cands = sorted(cands, key=lambda c: -c[2])[:14]
    ref = np.array(ref_mm, dtype=np.float32)
    razao_ref = np.linalg.norm(ref[0] - ref[1]) / np.linalg.norm(ref[0] - ref[3])
    melhor, nota_melhor = None, 1e9
    for combo in itertools.combinations(cands, 4):
        areas = [c[2] for c in combo]
        if max(areas) / min(areas) > 2.2:
            continue
        q = ordenar([(c[0], c[1]) for c in combo])
        topo, base = np.linalg.norm(q[0] - q[1]), np.linalg.norm(q[3] - q[2])
        esq, dir_ = np.linalg.norm(q[0] - q[3]), np.linalg.norm(q[1] - q[2])
        if min(topo, base, esq, dir_) < 1:
            continue
        razao = ((topo + base) / 2) / ((esq + dir_) / 2)
        nota = abs(np.log(razao / razao_ref)) * 3 + abs(np.log(topo / base)) + abs(np.log(esq / dir_))
        if not cv2.isContourConvex(q.reshape(-1, 1, 2)):
            continue
        if nota < nota_melhor:
            melhor, nota_melhor = q, nota
    if melhor is None or nota_melhor > 0.6:
        return None, len(cands)
    return melhor, len(cands)


def endireitar(cinza, quad, ref_mm, pagina_mm):
    """Leva a região do cartão para coordenadas em mm (origem no canto inferior
    esquerdo da página, como no layout)."""
    xs = [p[0] for p in ref_mm]
    ys = [p[1] for p in ref_mm]
    x0, x1, y0, y1 = min(xs) - 6, max(xs) + 6, min(ys) - 6, max(ys) + 6
    W, H = int((x1 - x0) * PX_MM), int((y1 - y0) * PX_MM)
    dst = np.array([((x - x0) * PX_MM, (y1 - y) * PX_MM) for x, y in ref_mm], dtype=np.float32)
    M = cv2.getPerspectiveTransform(quad, dst)
    warp = cv2.warpPerspective(cinza, M, (W, H), flags=cv2.INTER_LINEAR, borderValue=255)
    return warp, (x0, y1)


def medir(warp, origem, caixa, limiar):
    x0, y1 = origem
    bx, by, lado = caixa
    m = MARGEM_INTERNA
    c0 = int((bx + m - x0) * PX_MM)
    c1 = int((bx + lado - m - x0) * PX_MM)
    r0 = int((y1 - (by + lado - m)) * PX_MM)
    r1 = int((y1 - (by + m)) * PX_MM)
    roi = warp[r0:r1, c0:c1]
    if roi.size == 0:
        return 0.0, (c0, r0, c1, r1)
    return float((roi < limiar).mean()), (c0, r0, c1, r1)


def limiar_papel(warp):
    """Limiar Otsu entre papel e tinta, limitado para não confundir sombra com marca."""
    t, _ = cv2.threshold(warp, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return min(t, 170)


def classificar(fracoes):
    marcadas = [l for l, f in fracoes.items() if f >= LIMIAR_MARCA]
    duvidas = [l for l, f in fracoes.items() if LIMIAR_DUVIDA <= f < LIMIAR_MARCA]
    if len(marcadas) == 1 and not duvidas:
        return marcadas[0], "clara"
    if not marcadas and not duvidas:
        return "—", "sem marcação"
    if len(marcadas) >= 2:
        return "/".join(marcadas), "múltipla marcação"
    return "/".join(marcadas + duvidas) or "?", "ambígua"


def processar(caminho, layout, pagina_forcada=None, pasta_saida=None):
    img = cv2.imread(caminho)
    if img is None:
        return {"arquivo": caminho, "erro": "imagem ilegível"}
    cinza = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    qr, giro = ler_qr(cinza)
    res = {"arquivo": os.path.basename(caminho), "qr": qr, "alertas": []}
    if giro in DESFAZER_GIRO:
        # Sem isto, uma foto de cabeça para baixo troca A↔D e B↔C sem nenhum erro aparente.
        cinza = cv2.rotate(cinza, DESFAZER_GIRO[giro])
        res["alertas"].append(f"Foto girada {giro}°: endireitada pela orientação do QR.")
    if qr and qr.get("prova_id"):
        divergencias = [k for k in ("prova_id", "escola_id", "questoes")
                        if str(qr.get(k)) != str(layout.get(k))]
        # versão só é conferida quando o layout registra uma (layouts antigos não têm)
        if layout.get("versao") and str(qr.get("versao")) != str(layout["versao"]):
            divergencias.append(f"versão: foto {qr.get('versao')}, layout {layout['versao']}")
        if divergencias:
            res["erro"] = f"QR de outra prova ({', '.join(divergencias)} divergente). Correção interrompida: confirme a prova."
            return res
        pagina = int(qr["pagina"])
        if pagina_forcada and pagina_forcada != pagina:
            res["alertas"].append(f"--pagina {pagina_forcada} ignorado: o QR diz página {pagina}.")
    elif pagina_forcada:
        pagina = pagina_forcada
        res["alertas"].append("QR ilegível: página informada manualmente. Confirme que a foto é desta prova "
                              "e que está em pé (sem o QR não há como conferir a orientação).")
    else:
        res["erro"] = "QR ilegível. Peça foto melhor ou informe --pagina se a prova for identificada com segurança."
        return res
    res["pagina"] = pagina
    por_pag = layout["por_pagina"].get(str(pagina))
    if not por_pag:
        res["erro"] = f"A página {pagina} não tem cartão no layout."
        return res
    quad, ncand = achar_fiduciais(cinza, layout["fiduciais_mm"])
    if quad is None:
        res["erro"] = (f"Não localizei os 4 quadrados pretos do cartão ({ncand} candidatos). "
                       "Peça foto com a página inteira, sem sombra e sem cortar o rodapé.")
        return res
    warp, origem = endireitar(cinza, quad, layout["fiduciais_mm"], layout["pagina_mm"])
    conf = cv2.cvtColor(warp, cv2.COLOR_GRAY2BGR)
    limiar = limiar_papel(warp)
    leituras = {}
    for num, caixas in sorted(por_pag.items(), key=lambda kv: int(kv[0])):
        fr = {}
        for letra, caixa in caixas.items():
            f, (c0, r0, c1, r1) = medir(warp, origem, caixa, limiar)
            fr[letra] = round(f, 2)
            cor = (0, 160, 0) if f >= LIMIAR_MARCA else (0, 140, 255) if f >= LIMIAR_DUVIDA else (200, 200, 200)
            cv2.rectangle(conf, (c0, r0), (c1, r1), cor, 2)
        lida, situacao = classificar(fr)
        leituras[int(num)] = {"lida": lida, "leitura": situacao, "preenchimento": fr}
    res["leituras"] = leituras
    if pasta_saida:
        os.makedirs(pasta_saida, exist_ok=True)
        nome = os.path.splitext(os.path.basename(caminho))[0] + "_conferencia.png"
        cv2.imwrite(os.path.join(pasta_saida, nome), conf)
        res["conferencia"] = os.path.join(pasta_saida, nome)
    return res


def consolidar(resultados, layout, gabarito=None):
    linhas, pendencias = {}, []
    for r in resultados:
        for n, l in r.get("leituras", {}).items():
            if n in linhas:
                pendencias.append(f"Questão {n:02d} aparece em mais de uma foto ({r['arquivo']}).")
                if (linhas[n]["lida"], linhas[n]["leitura"]) != (l["lida"], l["leitura"]):
                    l = dict(l, lida=f"{linhas[n]['lida']}≠{l['lida']}", leitura="conflito entre fotos")
            linhas[n] = l
    faltando = [n for n in range(1, layout["questoes"] + 1) if n not in linhas]
    tabela = []
    acertos = 0
    for n in range(1, layout["questoes"] + 1):
        if n not in linhas:
            tabela.append({"questao": n, "lida": "—", "leitura": "página ausente", "resultado": "revisar"})
            continue
        l = linhas[n]
        resultado = "—"
        if gabarito:
            if l["leitura"] == "clara":
                ok = l["lida"] == gabarito["respostas"][n - 1]
                acertos += ok
                resultado = "correta" if ok else "incorreta"
            elif l["leitura"] == "sem marcação":
                resultado = "não respondida"
            else:
                resultado = "revisar"
        tabela.append({"questao": n, "lida": l["lida"], "leitura": l["leitura"], "resultado": resultado})
    resumo = {"questoes": layout["questoes"], "paginas_faltando": sorted({p for p, q in layout["por_pagina"].items()
                                                                          if any(int(n) in faltando for n in q)}),
              "pendencias": pendencias,
              "revisar": [t["questao"] for t in tabela if t["resultado"] == "revisar"
                          or t["leitura"] in ("ambígua", "múltipla marcação", "conflito entre fotos")]}
    if gabarito:
        resumo["acertos_claros"] = acertos
        if gabarito.get("valor") and not resumo["revisar"]:
            resumo["nota"] = round(acertos * float(gabarito["valor"]) / layout["questoes"], 2)
        elif gabarito.get("valor"):
            resumo["nota"] = "pendente: há questões para revisão humana"
    return tabela, resumo


EXT_IMAGEM = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff")


def expandir_entradas(entradas, tmpdir):
    """Pastas viram a lista de imagens dentro delas; PDFs viram uma imagem por página."""
    arquivos, avisos = [], []
    for e in entradas:
        if os.path.isdir(e):
            achados = sorted(os.path.join(e, f) for f in os.listdir(e) if f.lower().endswith(EXT_IMAGEM))
            if not achados:
                avisos.append(f"Pasta sem imagens: {e}")
            arquivos += achados
        elif e.lower().endswith(".pdf"):
            if not shutil.which("pdftoppm"):
                avisos.append(f"{e}: ler PDF exige o pdftoppm (poppler-utils). Envie as páginas como imagem.")
                continue
            prefixo = os.path.join(tmpdir, os.path.splitext(os.path.basename(e))[0])
            subprocess.run(["pdftoppm", "-r", "200", "-png", e, prefixo], check=True)
            arquivos += sorted(os.path.join(tmpdir, f) for f in os.listdir(tmpdir)
                               if f.startswith(os.path.basename(prefixo) + "-") and f.endswith(".png"))
        else:
            arquivos.append(e)
    return arquivos, avisos


def gravar_csv(caminho, tabela, resumo):
    """CSV com ponto e vírgula e BOM: abre direto no Excel em português e no Google Planilhas."""
    with open(caminho, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["questao", "lida", "leitura", "resultado"])
        for t in tabela:
            w.writerow([t["questao"], t["lida"], t["leitura"], t["resultado"]])
        w.writerow([])
        if "acertos_claros" in resumo:
            w.writerow(["acertos_claros", resumo["acertos_claros"]])
        if "nota" in resumo:
            w.writerow(["nota", str(resumo["nota"]).replace(".", ",")])
        w.writerow(["revisar", " ".join(f"{q:02d}" for q in resumo["revisar"]) or "—"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("layout")
    ap.add_argument("fotos", nargs="+", help="fotos, pasta de fotos ou PDF escaneado")
    ap.add_argument("--gabarito")
    ap.add_argument("--saida")
    ap.add_argument("--pagina", type=int)
    a = ap.parse_args()
    layout = json.load(open(a.layout, encoding="utf-8"))
    gabarito = json.load(open(a.gabarito, encoding="utf-8")) if a.gabarito else None
    if gabarito and gabarito.get("prova_id") != layout["prova_id"]:
        sys.exit("O gabarito é de outra prova. Nada foi corrigido.")
    if gabarito and gabarito.get("versao") and layout.get("versao") and gabarito["versao"] != layout["versao"]:
        sys.exit(f"O gabarito é da versão {gabarito['versao']} e o layout da versão {layout['versao']}. Nada foi corrigido.")
    with tempfile.TemporaryDirectory() as tmp:
        fotos, avisos = expandir_entradas(a.fotos, tmp)
        for av in avisos:
            print("ALERTA:", av)
        if not fotos:
            sys.exit("Nenhuma imagem para ler.")
        resultados = [processar(f, layout, a.pagina, a.saida) for f in fotos]
    for r in resultados:
        if r.get("erro"):
            print(f"[{r['arquivo']}] ERRO: {r['erro']}")
        for al in r.get("alertas", []):
            print(f"[{r['arquivo']}] ALERTA: {al}")
        if r.get("qr"):
            print(f"[{r['arquivo']}] QR: prova {r['qr'].get('prova_id')} · {r['qr'].get('escola_id')}"
                  f" · versão {r['qr'].get('versao')} · página {r.get('pagina')}")
    tabela, resumo = consolidar(resultados, layout, gabarito)
    print("\nQuestão | Lida | Leitura | Resultado")
    for t in tabela:
        print(f"{t['questao']:02d}      | {t['lida']:<4} | {t['leitura']} | {t['resultado']}")
    print("\nResumo:", json.dumps(resumo, ensure_ascii=False))
    if a.saida:
        os.makedirs(a.saida, exist_ok=True)
        with open(os.path.join(a.saida, "leitura.json"), "w", encoding="utf-8") as fh:
            json.dump({"resultados": resultados, "tabela": tabela, "resumo": resumo}, fh, ensure_ascii=False, indent=1, default=str)
        gravar_csv(os.path.join(a.saida, "resultado.csv"), tabela, resumo)
        print("Gravado:", os.path.join(a.saida, "leitura.json"), "e", os.path.join(a.saida, "resultado.csv"))
    if any(r.get("erro") for r in resultados):
        sys.exit(1)


if __name__ == "__main__":
    main()
