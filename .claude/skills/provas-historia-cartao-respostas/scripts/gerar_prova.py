#!/usr/bin/env python3
"""Gera a prova de História em PDF A4 com cabeçalho original, QR Code de
identificação e cartão de respostas A–D no rodapé de cada página.

Uso:
    python3 gerar_prova.py prova.json --saida out/ [--versoes 2]

--versoes N (2 a 4) gera as versões A, B, C... com as alternativas embaralhadas
em cada questão (a ordem das questões não muda). Cada versão tem seus próprios
arquivos (<base>_VA_aluno.pdf, <base>_VA_gabarito.json...) e o QR leva a letra
da versão, para o leitor recusar gabarito de outra versão. Questão com
"fixar_ordem": true (ex.: "todas as anteriores") não é embaralhada.

Saídas (prefixo = campo "arquivo_base" do JSON):
    <base>_aluno.pdf               prova do aluno (quadrados vazios, sem gabarito)
    <base>_layout.json             geometria do cartão e metadados do QR (sem gabarito)
    <base>_gabarito_professor.pdf  só se todas as questões tiverem "correta"
    <base>_gabarito.json           idem; usado por ler_cartao.py --gabarito

O cabeçalho é inserido como imagem, sem nenhuma alteração além da escala
proporcional. PDF de cabeçalho é convertido em imagem a 300 dpi (pdftoppm),
só a primeira página, e o aviso vai para a saída.
"""
import argparse
import copy
import hashlib
import io
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import STATE_DEFAULTS, Drawing
from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Flowable, Frame, Image, KeepTogether,
                                PageTemplate, Paragraph, Spacer, Table, TableStyle)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import layout as L  # noqa: E402

LETRAS = L.LETRAS
CABECALHO_MAX_H = 42.0   # mm
FAIXA_ID_H = 33.0        # faixa abaixo do cabeçalho: título, campos do aluno e QR
FAIXA_CONT_H = 33.0      # páginas 2+: faixa de continuação com QR


# ---------------------------------------------------------------- fontes
def registrar_fontes():
    """Fontes sem serifa, incorporadas ao PDF. Sem DejaVu/Liberation, cai
    para Helvetica (não incorporada) e avisa."""
    pares = [
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
    ]
    for reg, bold in pares:
        if os.path.exists(reg) and os.path.exists(bold):
            pdfmetrics.registerFont(TTFont("Sans", reg))
            pdfmetrics.registerFont(TTFont("Sans-Bold", bold))
            STATE_DEFAULTS["fontName"] = "Sans"   # o QR (reportlab.graphics) não puxa Times-Roman
            return "Sans", "Sans-Bold", []
    return "Helvetica", "Helvetica-Bold", ["Fonte TTF não encontrada: usei Helvetica, que não fica incorporada ao PDF."]


# ---------------------------------------------------------------- validação da especificação
def validar_spec(spec):
    erros, avisos = [], []
    for campo in ("arquivo_base", "prova_id", "escola_id", "cabecalho", "titulo", "questoes"):
        if not spec.get(campo):
            erros.append(f"Campo obrigatório ausente: {campo}")
    if spec.get("escola_id") and spec["escola_id"] not in ("escola_1", "escola_2", "escola_3"):
        erros.append("escola_id deve ser escola_1, escola_2 ou escola_3.")
    cab = spec.get("cabecalho")
    if cab and not os.path.exists(cab):
        erros.append(f"Arquivo do cabeçalho não encontrado: {cab}. Não crie um cabeçalho substituto.")
    qs = spec.get("questoes") or []
    corretas = []
    for i, q in enumerate(qs, 1):
        alts = q.get("alternativas")
        if not q.get("enunciado"):
            erros.append(f"Questão {i}: falta o enunciado.")
        if not isinstance(alts, list) or len(alts) != 4 or not all(str(a).strip() for a in alts):
            erros.append(f"Questão {i}: precisa de exatamente 4 alternativas preenchidas (A–D).")
        if "correta" in q:
            if q["correta"] not in LETRAS:
                erros.append(f"Questão {i}: 'correta' deve ser A, B, C ou D.")
            corretas.append(q["correta"])
        if q.get("imagem") and not q.get("fonte"):
            erros.append(f"Questão {i}: imagem sem 'fonte' (autor, data, acervo e link direto).")
        if q.get("imagem") and not os.path.exists(q["imagem"]):
            erros.append(f"Questão {i}: imagem não encontrada: {q['imagem']}")
        hab = str(q.get("habilidade", ""))
        if not hab:
            avisos.append(f"Questão {i}: sem 'habilidade'. Use o código conferido ou 'Código não verificado'.")
    if corretas and len(corretas) != len(qs):
        erros.append("Ou todas as questões têm 'correta', ou nenhuma tem.")
    if len(corretas) == len(qs) and qs:
        avisos += _avisos_gabarito(corretas)
    return erros, avisos


def _sequencias(lista):
    atual = []
    for x in lista:
        if atual and x == atual[-1]:
            atual.append(x)
        else:
            if atual:
                yield atual
            atual = [x]
    if atual:
        yield atual


# ---------------------------------------------------------------- cabeçalho
def carregar_cabecalho(caminho, tmpdir):
    avisos = []
    if caminho.lower().endswith(".pdf"):
        if not shutil.which("pdftoppm"):
            raise SystemExit("Cabeçalho em PDF exige o pdftoppm (poppler-utils).")
        saida = os.path.join(tmpdir, "cabecalho")
        subprocess.run(["pdftoppm", "-r", "300", "-f", "1", "-l", "1", "-png", "-singlefile", caminho, saida], check=True)
        caminho = saida + ".png"
        avisos.append("Cabeçalho em PDF convertido em imagem a 300 dpi (só a 1ª página). Confira se é só o cabeçalho.")
    elif caminho.lower().endswith((".docx", ".doc", ".odt")):
        raise SystemExit("Cabeçalho em DOCX: exporte o cabeçalho original como imagem ou PDF sem editá-lo "
                         "e rode de novo. O script não redesenha cabeçalhos.")
    img = PILImage.open(caminho)
    larg_px, alt_px = img.size
    dpi = img.info.get("dpi", (0, 0))[0] or 0
    w = L.LARGURA_UTIL
    h = w * alt_px / larg_px
    if h > CABECALHO_MAX_H:
        h = CABECALHO_MAX_H
        w = h * larg_px / alt_px
    dpi_efetivo = larg_px / (w / 25.4)
    if dpi_efetivo < 150:
        avisos.append(f"Cabeçalho em baixa resolução (~{dpi_efetivo:.0f} dpi na impressão). "
                      "Peça uma versão melhor; o original foi mantido sem alterações.")
    return caminho, w, h, avisos


# ---------------------------------------------------------------- QR
# Chaves curtas deixam o QR menor e com módulos maiores (leitura mais fácil na
# foto). ler_cartao.expandir_qr() devolve os nomes completos.
CHAVES_QR = {"s": "schema", "id": "prova_id", "e": "escola_id", "d": "disciplina", "v": "versao",
             "q": "questoes", "a": "alternativas", "p": "pagina", "n": "paginas"}


def payload_qr(spec, pagina, total):
    dados = {"s": "hp1", "id": spec["prova_id"], "e": spec["escola_id"], "d": "História",
             "v": spec.get("versao", "aluno"), "q": len(spec["questoes"]), "a": "ABCD",
             "p": pagina, "n": total}
    return json.dumps(dados, ensure_ascii=False, separators=(",", ":"))


def texto_cabe(canv, texto, fonte, tamanho, x, y, largura, minimo=8.0):
    """Escreve o texto sem passar da largura (mm): reduz a fonte até `minimo` e,
    se ainda não couber, corta com reticências. Evita invadir o QR."""
    t = tamanho
    while t > minimo and pdfmetrics.stringWidth(texto, fonte, t) > largura * mm:
        t -= 0.5
    if pdfmetrics.stringWidth(texto, fonte, t) > largura * mm:
        while texto and pdfmetrics.stringWidth(texto + "…", fonte, t) > largura * mm:
            texto = texto[:-1]
        texto = texto.rstrip() + "…"
    canv.setFont(fonte, t)
    canv.drawString(x * mm, y * mm, texto)


def rotulo_versao(spec):
    v = str(spec.get("versao") or "")
    return f"Versão {v}" if len(v) == 1 and v in "ABCD" else None


TERMOS_FIXOS = ("todas as anteriores", "nenhuma das anteriores", "todas as alternativas",
                "as alternativas", "a e b", "b e c", "a e c", "anterior")


def _avisos_gabarito(corretas):
    av = []
    n = len(corretas)
    cont = {l: corretas.count(l) for l in LETRAS}
    if n and max(cont.values()) > -(-n // 4) + 1:
        av.append(f"Gabarito concentrado: {cont}. Redistribua as letras corretas.")
    seq = max((len(x) for x in _sequencias(corretas)), default=0)
    if seq >= 3:
        av.append(f"Há {seq} questões seguidas com a mesma letra correta.")
    return av


def gerar_versoes(spec, n):
    """Devolve n cópias da especificação (A = ordem original) com as alternativas
    embaralhadas. Sorteio determinístico (mesma prova_id, mesmas versões) e
    escolhido entre várias tentativas para não concentrar o gabarito."""
    versoes, avisos = [], []
    for k, letra in enumerate(LETRAS[:n]):
        if k == 0:
            nova = copy.deepcopy(spec)
            nova["versao"] = letra
            versoes.append(nova)
            continue
        melhor = None
        for tentativa in range(300):
            semente = int(hashlib.sha256(f"{spec['prova_id']}|{letra}|{tentativa}".encode()).hexdigest()[:12], 16)
            rng = random.Random(semente)
            nova = copy.deepcopy(spec)
            nova["versao"] = letra
            for q in nova["questoes"]:
                if q.get("fixar_ordem"):
                    continue
                ordem = list(range(4))
                rng.shuffle(ordem)
                correta = LETRAS.index(q["correta"])
                q["alternativas"] = [q["alternativas"][i] for i in ordem]
                q["correta"] = LETRAS[ordem.index(correta)]
            corretas = [q["correta"] for q in nova["questoes"]]
            # versão diferente das anteriores e gabarito equilibrado
            if any(corretas == [q["correta"] for q in v["questoes"]] for v in versoes):
                continue
            nota = len(_avisos_gabarito(corretas))
            if melhor is None or nota < melhor[0]:
                melhor = (nota, nova)
            if nota == 0:
                break
        versoes.append(melhor[1])
    for i, q in enumerate(spec["questoes"], 1):
        texto = " ".join(str(a).lower() for a in q["alternativas"])
        if not q.get("fixar_ordem") and any(t in texto for t in TERMOS_FIXOS):
            avisos.append(f"Questão {i}: alternativa parece depender da posição (\"anterior\", \"A e B\"...). "
                          "Confira as versões ou marque \"fixar_ordem\": true.")
    return versoes, avisos


def desenhar_qr(canv, texto, x, y, lado):
    w = QrCodeWidget(texto, barLevel="M", barBorder=4)
    x1, y1, x2, y2 = w.getBounds()
    d = Drawing(lado * mm, lado * mm, transform=[lado * mm / (x2 - x1), 0, 0, lado * mm / (y2 - y1), 0, 0])
    d.add(w)
    renderPDF.draw(d, canv, x * mm, y * mm)


def legenda_qr(canv, fonte, cx, y_base):
    canv.setFont(fonte, 6.5)
    canv.drawCentredString(cx * mm, (y_base - 2.3) * mm, "Identificação da prova")
    canv.drawCentredString(cx * mm, (y_base - 4.8) * mm, "para correção")


# ---------------------------------------------------------------- marcador de página por questão
class Marcador(Flowable):
    def __init__(self, numero, registro):
        super().__init__()
        self.numero, self.registro = numero, registro
        self.width = self.height = 0

    def wrap(self, *a):
        return 0, 0

    def draw(self):
        self.registro[self.numero] = self.canv.getPageNumber()


# ---------------------------------------------------------------- documento
class Prova:
    def __init__(self, spec, cab_img, cab_w, cab_h, fonte, fonte_b):
        self.spec, self.cab_img, self.cab_w, self.cab_h = spec, cab_img, cab_w, cab_h
        self.f, self.fb = fonte, fonte_b
        self.paginas_questoes = {}   # página -> [números]
        self.total_paginas = 1

    # estilos
    def estilos(self):
        corpo = ParagraphStyle("corpo", fontName=self.f, fontSize=11, leading=14.5, alignment=TA_JUSTIFY)
        return {
            "enunciado": ParagraphStyle("enun", parent=corpo, fontName=self.f, spaceBefore=2),
            "texto": ParagraphStyle("texto", parent=corpo, fontSize=10.5, leading=14, leftIndent=8, rightIndent=8),
            "fonte": ParagraphStyle("fonte", parent=corpo, fontSize=8.5, leading=11, alignment=TA_LEFT, leftIndent=8),
            "alt": ParagraphStyle("alt", parent=corpo, alignment=TA_LEFT, leftIndent=26, firstLineIndent=-18, spaceBefore=1),
        }

    def flowables(self, registro):
        st = self.estilos()
        itens = []
        for i, q in enumerate(self.spec["questoes"], 1):
            bloco = [Marcador(i, registro),
                     Paragraph(f'<font name="{self.fb}">QUESTÃO {i:02d}</font> &nbsp; {escape(q["enunciado"])}', st["enunciado"])]
            if q.get("texto_base"):
                bloco += [Spacer(1, 2), Paragraph(escape(q["texto_base"]).replace("\n", "<br/>"), st["texto"])]
            if q.get("imagem"):
                im = PILImage.open(q["imagem"])
                iw, ih = im.size
                w = min(120 * mm, iw * 0.75)
                h = w * ih / iw
                if h > 70 * mm:
                    h, w = 70 * mm, 70 * mm * iw / ih
                bloco += [Spacer(1, 3), Image(q["imagem"], width=w, height=h)]
            if q.get("fonte"):
                bloco += [Paragraph("Fonte: " + escape(q["fonte"]), st["fonte"])]
            bloco.append(Spacer(1, 3))
            for letra, alt in zip(LETRAS, q["alternativas"]):
                bloco.append(Paragraph(f'<font name="{self.fb}">{letra})</font>&nbsp;&nbsp;{escape(str(alt))}', st["alt"]))
            bloco.append(Spacer(1, 9))
            itens.append(KeepTogether(bloco))
        return itens

    # desenho fixo de cada página
    def desenhar_pagina(self, canv, doc):
        p = canv.getPageNumber()
        canv.saveState()
        topo = L.PAGE_H - L.MARGEM_TOPO
        if p == 1:
            x = L.MARGEM_X + (L.LARGURA_UTIL - self.cab_w) / 2
            canv.drawImage(self.cab_img, x * mm, (topo - self.cab_h) * mm, self.cab_w * mm, self.cab_h * mm,
                           preserveAspectRatio=True, mask="auto")
            faixa_topo = topo - self.cab_h - 3
            self.faixa_identificacao(canv, faixa_topo)
        else:
            self.faixa_continuacao(canv, topo, p)
        self.desenhar_cartao(canv, p)
        canv.setFont(self.f, 8)
        canv.drawCentredString(L.PAGE_W / 2 * mm, (L.MARGEM_BASE - 7) * mm,
                               f"{self.spec['prova_id']} · página {p} de {self.total_paginas}")
        canv.restoreState()

    def faixa_identificacao(self, canv, topo):
        s = self.spec
        qr_x = L.MARGEM_X + L.LARGURA_UTIL - L.QR_LADO
        desenhar_qr(canv, payload_qr(s, 1, self.total_paginas), qr_x, topo - L.QR_LADO, L.QR_LADO)
        legenda_qr(canv, self.f, qr_x + L.QR_LADO / 2, topo - L.QR_LADO)
        larg = L.LARGURA_UTIL - L.QR_LADO - 4
        x = L.MARGEM_X
        texto_cabe(canv, s["titulo"], self.fb, 12.5, x, topo - 5, larg)
        linha2 = " · ".join(v for v in (f"Componente: História", s.get("ano_turma"), s.get("trimestre"),
                                        f"Valor: {s['valor']}" if s.get("valor") else None,
                                        rotulo_versao(s)) if v)
        texto_cabe(canv, linha2, self.f, 10, x, topo - 11, larg)
        canv.setFont(self.f, 10)
        canv.setLineWidth(0.8)
        y = topo - 19
        canv.drawString(x * mm, y * mm, "Nome:")
        canv.line((x + 12) * mm, (y - 0.8) * mm, (x + larg) * mm, (y - 0.8) * mm)
        y = topo - 26
        canv.drawString(x * mm, y * mm, "Nº:")
        canv.line((x + 7) * mm, (y - 0.8) * mm, (x + 22) * mm, (y - 0.8) * mm)
        canv.drawString((x + 26) * mm, y * mm, "Data:")
        canv.line((x + 37) * mm, (y - 0.8) * mm, (x + 62) * mm, (y - 0.8) * mm)
        if s.get("professor"):
            texto_cabe(canv, f"Prof.: {s['professor']}", self.f, 10, x + 66, y, larg - 66)

    def faixa_continuacao(self, canv, topo, p):
        s = self.spec
        qr_lado = L.QR_LADO
        qr_x = L.MARGEM_X + L.LARGURA_UTIL - qr_lado
        desenhar_qr(canv, payload_qr(s, p, self.total_paginas), qr_x, topo - qr_lado, qr_lado)
        legenda_qr(canv, self.f, qr_x + qr_lado / 2, topo - qr_lado)
        extra = f" · {rotulo_versao(s)}" if rotulo_versao(s) else ""
        texto_cabe(canv, f"{s['titulo']} — continuação{extra}", self.fb, 11, L.MARGEM_X, topo - 5,
                   qr_x - 4 - L.MARGEM_X)
        canv.setFont(self.f, 10)
        canv.drawString(L.MARGEM_X * mm, (topo - 13) * mm, "Nome:")
        canv.setLineWidth(0.8)
        canv.line((L.MARGEM_X + 12) * mm, (topo - 13.8) * mm, (qr_x - 4) * mm, (topo - 13.8) * mm)

    def desenhar_cartao(self, canv, p):
        numeros = self.paginas_questoes.get(p, [])
        if not numeros:
            return
        x0, y0, w, h = L.retangulo_cartao()
        canv.setStrokeColorRGB(0, 0, 0)
        canv.setFillColorRGB(0, 0, 0)
        for (cx, cy) in L.centros_fiduciais():
            canv.rect((cx - L.FIDUCIAL / 2) * mm, (cy - L.FIDUCIAL / 2) * mm, L.FIDUCIAL * mm, L.FIDUCIAL * mm, stroke=0, fill=1)
        canv.setFont(self.fb, 10)
        canv.drawCentredString((x0 + w / 2) * mm, (y0 + h - 2 - 5) * mm,
                               f"CARTÃO DE RESPOSTAS — questões {numeros[0]:02d} a {numeros[-1]:02d}")
        canv.setFont(self.f, 8.5)
        canv.drawCentredString((x0 + w / 2) * mm, (y0 + 1.2) * mm,
                               "Marque uma única alternativa por questão. Preencha o quadrado inteiro, sem rasurar.")
        caixas, ncol, inicio_x, topo_grade = L.caixas_da_pagina(numeros)
        canv.setFont(self.fb, 10)
        for c in range(ncol):
            cx = inicio_x + c * (L.COL_LARGURA + L.COL_GAP)
            ty = topo_grade + 2
            canv.drawString((cx + 1) * mm, ty * mm, "Q")
            for j, letra in enumerate(LETRAS):
                canv.drawCentredString((cx + L.NUM_LARGURA + j * L.PASSO_CAIXA + L.CAIXA / 2) * mm, ty * mm, letra)
        canv.setLineWidth(1.2)
        for n, info in caixas.items():
            nx, ny = info["numero_xy"]
            canv.setFont(self.fb, 11)
            canv.drawString(nx * mm, (ny - 1.6) * mm, f"{n:02d}")
            for letra in LETRAS:
                bx, by, lado = info["caixas"][letra]
                canv.rect(bx * mm, by * mm, lado * mm, lado * mm, stroke=1, fill=0)

    # montagem em duas passadas: a 1ª descobre em que página cada questão começa
    def construir(self, destino):
        def doc_para(alvo):
            doc = BaseDocTemplate(alvo, pagesize=(L.PAGE_W * mm, L.PAGE_H * mm),
                                  leftMargin=L.MARGEM_X * mm, rightMargin=L.MARGEM_X * mm,
                                  topMargin=L.MARGEM_TOPO * mm, bottomMargin=L.MARGEM_BASE * mm,
                                  title=self.spec["titulo"], author=self.spec.get("professor", ""),
                                  subject="Avaliação de História", initialFontName=self.f)
            base = L.MARGEM_BASE + L.CARTAO_H + L.CARTAO_ESPACO
            topo1 = L.PAGE_H - L.MARGEM_TOPO - self.cab_h - 3 - FAIXA_ID_H
            topo2 = L.PAGE_H - L.MARGEM_TOPO - FAIXA_CONT_H
            f1 = Frame(L.MARGEM_X * mm, base * mm, L.LARGURA_UTIL * mm, (topo1 - base) * mm, id="f1",
                       leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
            f2 = Frame(L.MARGEM_X * mm, base * mm, L.LARGURA_UTIL * mm, (topo2 - base) * mm, id="f2",
                       leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
            doc.addPageTemplates([PageTemplate("primeira", [f1], onPage=self.desenhar_pagina, autoNextPageTemplate="demais"),
                                  PageTemplate("demais", [f2], onPage=self.desenhar_pagina)])
            return doc

        reg1 = {}
        buf = io.BytesIO()
        doc_para(buf).build(self.flowables(reg1))
        self.total_paginas = max(reg1.values())
        mapa = {}
        for n, p in sorted(reg1.items()):
            mapa.setdefault(p, []).append(n)
        self.paginas_questoes = mapa
        reg2 = {}
        doc_para(destino).build(self.flowables(reg2))
        if reg2 != reg1:
            raise RuntimeError("A paginação mudou entre as passadas; o cartão ficaria errado.")
        return mapa


def gerar_uma(spec, saida, nome_base, fonte, fonte_b, cab):
    """Gera PDF do aluno, layout e (se houver) gabarito de uma versão."""
    cab_img, cab_w, cab_h = cab
    base = os.path.join(saida, nome_base)
    prova = Prova(spec, cab_img, cab_w, cab_h, fonte, fonte_b)
    mapa = prova.construir(base + "_aluno.pdf")
    layout = {
        "schema": "historia-prova-layout-v1",
        "prova_id": spec["prova_id"],
        "escola_id": spec["escola_id"],
        "versao": spec.get("versao", "aluno"),
        "questoes": len(spec["questoes"]),
        "paginas": prova.total_paginas,
        "pagina_mm": [L.PAGE_W, L.PAGE_H],
        "fiduciais_mm": L.centros_fiduciais(),
        "fiducial_lado_mm": L.FIDUCIAL,
        "por_pagina": {},
    }
    for p, nums in mapa.items():
        caixas, *_ = L.caixas_da_pagina(nums)
        layout["por_pagina"][str(p)] = {str(n): {k: list(v) for k, v in info["caixas"].items()} for n, info in caixas.items()}
    with open(base + "_layout.json", "w", encoding="utf-8") as fh:
        json.dump(layout, fh, ensure_ascii=False, indent=1)
    gerados = [base + "_aluno.pdf", base + "_layout.json"]
    if all("correta" in q for q in spec["questoes"]):
        gab = {"prova_id": spec["prova_id"], "versao": layout["versao"], "valor": spec.get("valor"),
               "respostas": [q["correta"] for q in spec["questoes"]]}
        with open(base + "_gabarito.json", "w", encoding="utf-8") as fh:
            json.dump(gab, fh, ensure_ascii=False, indent=1)
        gerar_gabarito_pdf(spec, base + "_gabarito_professor.pdf", fonte, fonte_b)
        gerados += [base + "_gabarito_professor.pdf", base + "_gabarito.json"]
    return gerados, mapa


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--saida", default="saida")
    ap.add_argument("--versoes", type=int, default=1, help="1 (padrão) ou 2 a 4 versões com alternativas embaralhadas")
    a = ap.parse_args()

    with open(a.spec, encoding="utf-8") as fh:
        spec = json.load(fh)
    base_dir = os.path.dirname(os.path.abspath(a.spec))
    for chave in ("cabecalho",):
        if spec.get(chave) and not os.path.isabs(spec[chave]):
            spec[chave] = os.path.join(base_dir, spec[chave])
    for q in spec.get("questoes", []):
        if q.get("imagem") and not os.path.isabs(q["imagem"]):
            q["imagem"] = os.path.join(base_dir, q["imagem"])

    erros, avisos = validar_spec(spec)
    if not 1 <= a.versoes <= 4:
        erros.append("--versoes deve ser de 1 a 4.")
    if a.versoes > 1 and not all("correta" in q for q in spec.get("questoes") or [{}]):
        erros.append("Para gerar versões, todas as questões precisam de 'correta' (senão não há gabarito de cada versão).")
    if erros:
        print("ERROS — nada foi gerado:")
        for e in erros:
            print("  -", e)
        sys.exit(2)

    if a.versoes > 1:
        specs, av_v = gerar_versoes(spec, a.versoes)
        avisos = [v for v in avisos if not v.startswith(("Gabarito concentrado", "Há "))] + av_v
        for v in specs:
            avisos += [f"Versão {v['versao']}: {x}" for x in _avisos_gabarito([q["correta"] for q in v["questoes"]])]
        nomes = [f"{spec['arquivo_base']}_V{v['versao']}" for v in specs]
    else:
        specs, nomes = [spec], [spec["arquivo_base"]]

    os.makedirs(a.saida, exist_ok=True)
    fonte, fonte_b, av_f = registrar_fontes()
    avisos += av_f
    gerados, paginacoes = [], {}
    with tempfile.TemporaryDirectory() as tmp:
        cab_img, cab_w, cab_h, av_c = carregar_cabecalho(spec["cabecalho"], tmp)
        avisos += av_c
        for v, nome in zip(specs, nomes):
            g, mapa = gerar_uma(v, a.saida, nome, fonte, fonte_b, (cab_img, cab_w, cab_h))
            gerados += g
            paginacoes[v.get("versao", "aluno")] = {p: f"{n[0]}–{n[-1]}" for p, n in mapa.items()}

    print("Gerado:")
    for g in gerados:
        print("  ", g)
    for v, pag in paginacoes.items():
        print(f"Questões por página{'' if len(paginacoes) == 1 else f' (versão {v})'}:", pag)
    if len(specs) > 1:
        print("Gabaritos:", " | ".join(f"{v['versao']}: " + "".join(q["correta"] for q in v["questoes"]) for v in specs))
        print("Distribua as versões alternadas (vizinhos com versões diferentes).")
    if avisos:
        print("AVISOS:")
        for v in avisos:
            print("  -", v)


def gerar_gabarito_pdf(spec, destino, f, fb):
    from reportlab.platypus import SimpleDocTemplate
    st = ParagraphStyle("g", fontName=f, fontSize=9, leading=11.5)
    stb = ParagraphStyle("gb", parent=st, fontName=fb)
    linhas = [[Paragraph(t, stb) for t in ("Q", "Resp.", "Habilidade", "Dificuldade", "Justificativa")]]
    for i, q in enumerate(spec["questoes"], 1):
        linhas.append([Paragraph(f"{i:02d}", st), Paragraph(f'<font name="{fb}">{q["correta"]}</font>', st),
                       Paragraph(escape(str(q.get("habilidade", "Código não verificado"))), st),
                       Paragraph(escape(str(q.get("dificuldade", "—"))), st),
                       Paragraph(escape(str(q.get("justificativa", "—"))), st)])
    t = Table(linhas, colWidths=[10 * mm, 15 * mm, 40 * mm, 25 * mm, 84 * mm], repeatRows=1)
    t.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), f), ("GRID", (0, 0), (-1, -1), 0.6, (0, 0, 0)), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("BACKGROUND", (0, 0), (-1, 0), (0.88, 0.88, 0.88))]))
    titulo = ParagraphStyle("t", fontName=fb, fontSize=13, leading=16)
    rv = rotulo_versao(spec)
    doc = SimpleDocTemplate(destino, pagesize=(L.PAGE_W * mm, L.PAGE_H * mm),
                            leftMargin=L.MARGEM_X * mm, rightMargin=L.MARGEM_X * mm,
                            topMargin=L.MARGEM_TOPO * mm, bottomMargin=L.MARGEM_BASE * mm, initialFontName=f)
    seq = " ".join(f"{i:02d}-{q['correta']}" for i, q in enumerate(spec["questoes"], 1))
    doc.build([Paragraph(f"GABARITO DO PROFESSOR — {escape(spec['titulo'])}" + (f" — {rv.upper()}" if rv else ""), titulo),
               Paragraph(f"{escape(spec['prova_id'])} · {escape(spec.get('ano_turma', ''))} · não entregar aos estudantes", st),
               Spacer(1, 4), Paragraph(seq, stb), Spacer(1, 6), t])


if __name__ == "__main__":
    main()
