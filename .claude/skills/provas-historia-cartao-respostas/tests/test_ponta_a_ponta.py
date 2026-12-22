#!/usr/bin/env python3
"""Teste de ponta a ponta da skill. Roda com:
    python3 tests/test_ponta_a_ponta.py        (ou pytest tests/)

1. gera a prova de exemplo com um cabeçalho de TESTE (não é escola real);
2. valida o PDF (QR, cartão, quadrados vazios, fontes);
3. simula um aluno marcando o cartão e fotos de celular (perspectiva, rotação,
   sombra, desfoque, ruído, JPEG) e confere a leitura;
4. confere os bloqueios: QR de outra prova, rodapé cortado, especificação inválida.
"""
import copy
import json
import os
import subprocess
import sys
import tempfile

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
SCRIPTS = os.path.join(RAIZ, "scripts")
sys.path.insert(0, SCRIPTS)
import gerar_prova  # noqa: E402
import ler_cartao  # noqa: E402

DPI = 200
RNG = np.random.default_rng(7)


def criar_cabecalho_teste(destino):
    W, H = 2400, 420
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    try:
        fb = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 64)
        f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 40)
    except OSError:
        fb = f = ImageFont.load_default()
    d.rectangle([4, 4, W - 5, H - 5], outline="black", width=6)
    d.rectangle([40, 60, 330, 360], fill="black")  # bloco preto: não pode ser confundido com fiducial
    d.text((380, 90), "CABEÇALHO DE TESTE", font=fb, fill="black")
    d.text((380, 190), "Não é uma escola real. Substitua pelo cabeçalho original.", font=f, fill="black")
    im.save(destino, dpi=(300, 300))


def gerar(tmp, spec_extra=None, args=()):
    spec = json.load(open(os.path.join(RAIZ, "exemplos", "prova_exemplo.json"), encoding="utf-8"))
    if spec_extra:
        spec.update(spec_extra)
    criar_cabecalho_teste(os.path.join(tmp, "cabecalho_teste.png"))
    caminho = os.path.join(tmp, "prova.json")
    json.dump(spec, open(caminho, "w", encoding="utf-8"), ensure_ascii=False)
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "gerar_prova.py"), caminho, "--saida", os.path.join(tmp, "out"), *args],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    base = os.path.join(tmp, "out", spec["arquivo_base"])
    return spec, base


def renderizar(pdf, tmp, prefixo="p"):
    subprocess.run(["pdftoppm", "-r", str(DPI), "-png", pdf, os.path.join(tmp, prefixo)], check=True)
    return sorted(os.path.join(tmp, f) for f in os.listdir(tmp) if f.startswith(prefixo + "-") and f.endswith(".png"))


def mm_px(x, y):
    return x * DPI / 25.4, (297 - y) * DPI / 25.4


def marcar(img, caixa, estilo):
    bx, by, lado = caixa
    x0, y1 = mm_px(bx, by)
    x1, y0 = mm_px(bx + lado, by + lado)
    pad = 0.12 * (x1 - x0)
    d = ImageDraw.Draw(img)
    if estilo == "cheio":          # caneta preenchendo, com falhas
        for k in range(14):
            yy = y0 + pad + k * (y1 - y0 - 2 * pad) / 13
            d.line([(x0 + pad + RNG.uniform(-2, 2), yy), (x1 - pad + RNG.uniform(-2, 2), yy + RNG.uniform(-2, 2))],
                   fill=(25, 25, 60), width=int(DPI * 0.7 / 25.4))
    elif estilo == "x":            # X de caneta grossa
        w = int(DPI * 1.0 / 25.4)
        d.line([(x0 + pad, y0 + pad), (x1 - pad, y1 - pad)], fill=(20, 20, 70), width=w)
        d.line([(x1 - pad, y0 + pad), (x0 + pad, y1 - pad)], fill=(20, 20, 70), width=w)
    elif estilo == "leve":         # risco curto e fraco: tem de cair em revisão
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        d.ellipse([cx - 9, cy - 9, cx + 9, cy + 9], fill=(70, 70, 90))


def foto_celular(img_pil, severidade=1.0):
    """Perspectiva, rotação, fundo de mesa, sombra, desfoque, ruído e JPEG."""
    im = cv2.cvtColor(np.array(img_pil), cv2.COLOR_RGB2BGR)
    h, w = im.shape[:2]
    borda = int(0.08 * w)
    fundo = np.full((h + 2 * borda, w + 2 * borda, 3), (95, 110, 125), np.uint8)
    fundo[borda:borda + h, borda:borda + w] = im
    H, W = fundo.shape[:2]
    src = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
    j = 0.045 * severidade
    dst = src + np.float32(RNG.uniform(-j, j, (4, 2)) * [W, H])
    M = cv2.getPerspectiveTransform(src, dst)
    foto = cv2.warpPerspective(fundo, M, (W, H), borderValue=(80, 90, 100))
    ang = RNG.uniform(-6, 6) * severidade
    R = cv2.getRotationMatrix2D((W / 2, H / 2), ang, 1.0)
    foto = cv2.warpAffine(foto, R, (W, H), borderValue=(80, 90, 100))
    grad = np.linspace(1.0, 0.62, W)[None, :, None] * np.linspace(1.0, 0.85, H)[:, None, None]
    foto = np.clip(foto * grad, 0, 255).astype(np.uint8)
    foto = cv2.GaussianBlur(foto, (5, 5), 1.1)
    foto = np.clip(foto + RNG.normal(0, 6, foto.shape), 0, 255).astype(np.uint8)
    foto = cv2.resize(foto, (1900, int(1900 * H / W)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", foto, [cv2.IMWRITE_JPEG_QUALITY, 72])
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


# respostas simuladas do aluno: (letra(s), estilo)
ALUNO = {1: ("C", "cheio"), 2: ("A", "cheio"), 3: ("B", "cheio"), 4: ("B", "x"),
         5: (None, None), 6: ("D", "cheio"), 7: (("B", "C"), "cheio"), 8: ("A", "leve")}
ESPERADO = {1: ("C", "clara", "correta"), 2: ("A", "clara", "correta"), 3: ("B", "clara", "incorreta"),
            5: ("—", "sem marcação", "não respondida"), 6: ("D", "clara", "correta"),
            7: ("B/C", "múltipla marcação", "revisar")}


def test_gerar_e_validar():
    with tempfile.TemporaryDirectory() as tmp:
        spec, base = gerar(tmp)
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "validar_prova.py"), base + "_aluno.pdf",
                            base + "_layout.json", "--gabarito", base + "_gabarito.json"], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        layout = json.load(open(base + "_layout.json", encoding="utf-8"))
        assert "respostas" not in json.dumps(layout) and "correta" not in json.dumps(layout)
        assert layout["questoes"] == len(spec["questoes"])


def test_leitura_fotos_de_celular():
    with tempfile.TemporaryDirectory() as tmp:
        spec, base = gerar(tmp)
        layout = json.load(open(base + "_layout.json", encoding="utf-8"))
        gab = json.load(open(base + "_gabarito.json", encoding="utf-8"))
        paginas = renderizar(base + "_aluno.pdf", tmp)
        fotos = []
        for p, caminho in enumerate(paginas, 1):
            img = Image.open(caminho).convert("RGB")
            for num, caixas in layout["por_pagina"].get(str(p), {}).items():
                letras, estilo = ALUNO[int(num)]
                if letras is None:
                    continue
                for letra in (letras if isinstance(letras, tuple) else (letras,)):
                    marcar(img, caixas[letra], estilo)
            foto = foto_celular(img)
            destino = os.path.join(tmp, f"foto_{p}.jpg")
            cv2.imwrite(destino, foto)
            fotos.append(destino)
        resultados = [ler_cartao.processar(f, layout, pasta_saida=os.path.join(tmp, "conf")) for f in fotos]
        for r in resultados:
            assert not r.get("erro"), r
            assert r["qr"]["prova_id"] == spec["prova_id"]
        tabela, resumo = ler_cartao.consolidar(resultados, layout, gab)
        por_q = {t["questao"]: t for t in tabela}
        for n, (lida, leitura, resultado) in ESPERADO.items():
            t = por_q[n]
            assert (t["lida"], t["leitura"], t["resultado"]) == (lida, leitura, resultado), (n, t)
        # X grosso: pode ser lido como B (claro) ou ir para revisão, nunca como outra letra
        assert (por_q[4]["lida"], por_q[4]["leitura"]) == ("B", "clara") or por_q[4]["leitura"] == "ambígua", por_q[4]
        # marca fraca nunca vira acerto silencioso
        assert por_q[8]["resultado"] in ("revisar", "não respondida"), por_q[8]
        assert por_q[8]["leitura"] != "clara", por_q[8]
        assert isinstance(resumo["nota"], str), "com questões em revisão a nota tem de ficar pendente"
        return tabela, resumo


def test_bloqueios():
    with tempfile.TemporaryDirectory() as tmp:
        spec, base = gerar(tmp)
        layout = json.load(open(base + "_layout.json", encoding="utf-8"))
        pag1 = renderizar(base + "_aluno.pdf", tmp)[0]
        # QR de outra prova
        outro = copy.deepcopy(layout)
        outro["prova_id"] = "HIST-2026-OUTRA"
        r = ler_cartao.processar(pag1, outro)
        assert r.get("erro") and "outra prova" in r["erro"], r
        # rodapé cortado: sem os 4 quadrados do cartão
        img = cv2.imread(pag1)
        corte = os.path.join(tmp, "cortada.png")
        cv2.imwrite(corte, img[: int(img.shape[0] * 0.72)])
        r = ler_cartao.processar(corte, layout)
        assert r.get("erro") and "quadrados pretos" in r["erro"], r
        # especificação inválida: 3 alternativas e cabeçalho inexistente
        ruim = json.load(open(os.path.join(RAIZ, "exemplos", "prova_exemplo.json"), encoding="utf-8"))
        ruim["questoes"][0]["alternativas"] = ruim["questoes"][0]["alternativas"][:3]
        ruim["cabecalho"] = "/nao/existe.png"
        erros, _ = gerar_prova.validar_spec(ruim)
        assert any("4 alternativas" in e for e in erros) and any("cabeçalho" in e for e in erros), erros


def test_foto_girada_e_fotos_repetidas():
    """Foto de lado ou de cabeça para baixo não pode trocar A↔D / B↔C em silêncio;
    duas fotos da mesma página com leituras diferentes vão para revisão."""
    with tempfile.TemporaryDirectory() as tmp:
        spec, base = gerar(tmp)
        layout = json.load(open(base + "_layout.json", encoding="utf-8"))
        img = Image.open(renderizar(base + "_aluno.pdf", tmp)[0]).convert("RGB")
        marcadas = {"1": "C", "2": "A", "3": "D"}
        for num, letra in marcadas.items():
            marcar(img, layout["por_pagina"]["1"][num][letra], "cheio")
        foto = foto_celular(img, 0.5)
        for nome, giro in (("90", cv2.ROTATE_90_CLOCKWISE), ("180", cv2.ROTATE_180),
                           ("270", cv2.ROTATE_90_COUNTERCLOCKWISE)):
            caminho = os.path.join(tmp, f"girada_{nome}.jpg")
            cv2.imwrite(caminho, cv2.rotate(foto, giro))
            r = ler_cartao.processar(caminho, layout)
            assert not r.get("erro"), (nome, r)
            lidas = {str(n): (l["lida"], l["leitura"]) for n, l in r["leituras"].items()}
            assert lidas == {n: (l, "clara") for n, l in marcadas.items()}, (nome, lidas)
            assert any("girada" in a for a in r["alertas"]), (nome, r["alertas"])
        a = {"arquivo": "a.jpg", "leituras": {1: {"lida": "C", "leitura": "clara", "preenchimento": {}}}}
        b = {"arquivo": "b.jpg", "leituras": {1: {"lida": "D", "leitura": "clara", "preenchimento": {}}}}
        tabela, resumo = ler_cartao.consolidar([a, b], layout, {"respostas": ["C"] * layout["questoes"], "valor": 10})
        assert tabela[0]["leitura"] == "conflito entre fotos" and tabela[0]["resultado"] == "revisar", tabela[0]
        assert 1 in resumo["revisar"] and isinstance(resumo["nota"], str), resumo


def test_versoes_e_planilha():
    """Versões A/B: alternativas embaralhadas com gabarito certo, título longo não cobre o QR,
    foto de uma versão não é corrigida com a outra, PDF escaneado vira CSV."""
    with tempfile.TemporaryDirectory() as tmp:
        titulo = "Avaliação Trimestral de História — Revolução Industrial, Trabalho Fabril e Movimentos Operários"
        spec, base = gerar(tmp, {"titulo": titulo}, args=("--versoes", "2"))
        bA, bB = base + "_VA", base + "_VB"
        gA = json.load(open(bA + "_gabarito.json", encoding="utf-8"))
        gB = json.load(open(bB + "_gabarito.json", encoding="utf-8"))
        assert (gA["versao"], gB["versao"]) == ("A", "B") and gA["respostas"] != gB["respostas"]
        # A é a ordem original; em B a letra correta aponta para o mesmo texto
        orig = spec["questoes"]
        assert gA["respostas"] == [q["correta"] for q in orig]
        textoB = __import__("pypdf").PdfReader(bB + "_aluno.pdf")
        textoB = " ".join(p.extract_text() for p in textoB.pages)
        assert "Versão B" in textoB
        for v in ("A", "B"):
            b = base + f"_V{v}"
            r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "validar_prova.py"), b + "_aluno.pdf",
                                b + "_layout.json", "--gabarito", b + "_gabarito.json"], capture_output=True, text=True)
            assert r.returncode == 0, (v, r.stdout)
        # o embaralhamento preserva a alternativa correta: recria B pela mesma função
        versoes, _ = gerar_prova.gerar_versoes(spec, 2)
        for qo, qb, letra in zip(orig, versoes[1]["questoes"], gB["respostas"]):
            assert sorted(qo["alternativas"]) == sorted(qb["alternativas"])
            assert qb["alternativas"]["ABCD".index(letra)] == qo["alternativas"]["ABCD".index(qo["correta"])]
        # aluno da versão B marca as corretas da B; prova escaneada em PDF
        layB = json.load(open(bB + "_layout.json", encoding="utf-8"))
        paginas = renderizar(bB + "_aluno.pdf", tmp, "b")
        imgs = []
        for p, caminho in enumerate(paginas, 1):
            img = Image.open(caminho).convert("RGB")
            for num, caixas in layB["por_pagina"].get(str(p), {}).items():
                marcar(img, caixas[gB["respostas"][int(num) - 1]], "cheio")
            imgs.append(img)
        scan = os.path.join(tmp, "escaneado.pdf")
        imgs[0].save(scan, save_all=True, append_images=imgs[1:], resolution=DPI)
        saida = os.path.join(tmp, "leitura")
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "ler_cartao.py"), bB + "_layout.json", scan,
                            "--gabarito", bB + "_gabarito.json", "--saida", saida], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        linhas = open(os.path.join(saida, "resultado.csv"), encoding="utf-8-sig").read().splitlines()
        assert linhas[0] == "questao;lida;leitura;resultado"
        assert all(l.endswith(";clara;correta") for l in linhas[1:1 + spec_q(spec)]), linhas
        assert "nota;10,0" in linhas, linhas
        # a mesma foto com o layout/gabarito da versão A: recusada
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "ler_cartao.py"), bA + "_layout.json", scan,
                            "--gabarito", bA + "_gabarito.json"], capture_output=True, text=True)
        assert r.returncode == 1 and "versão" in r.stdout, r.stdout
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "ler_cartao.py"), bB + "_layout.json", scan,
                            "--gabarito", bA + "_gabarito.json"], capture_output=True, text=True)
        assert r.returncode != 0 and "versão A" in (r.stdout + r.stderr), r.stdout + r.stderr


def spec_q(spec):
    return len(spec["questoes"])


if __name__ == "__main__":
    test_gerar_e_validar()
    print("ok  gerar e validar")
    tabela, resumo = test_leitura_fotos_de_celular()
    print("ok  leitura de fotos simuladas")
    for t in tabela:
        print(f"    {t['questao']:02d} | {t['lida']:<4} | {t['leitura']:<18} | {t['resultado']}")
    print("    resumo:", json.dumps(resumo, ensure_ascii=False))
    test_bloqueios()
    print("ok  bloqueios")
    test_foto_girada_e_fotos_repetidas()
    print("ok  foto girada e fotos repetidas")
    test_versoes_e_planilha()
    print("ok  versões A/B, PDF escaneado e planilha CSV")
    print("TODOS OS TESTES PASSARAM")
