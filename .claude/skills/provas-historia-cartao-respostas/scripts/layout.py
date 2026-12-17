"""Geometria comum do cartão de respostas (milímetros, origem no canto
inferior esquerdo da página A4). gerar_prova.py desenha com estes valores e
ler_cartao.py lê com eles, por meio do *_layout.json. Mudar um número aqui
muda o cartão: gere a prova de novo antes de corrigir."""

PAGE_W, PAGE_H = 210.0, 297.0
MARGEM_X, MARGEM_TOPO, MARGEM_BASE = 18.0, 14.0, 14.0
LARGURA_UTIL = PAGE_W - 2 * MARGEM_X            # 174 mm

# Cartão: bloco fixo no rodapé de cada página
CARTAO_H = 48.0                                  # altura do bloco
CARTAO_ESPACO = 5.0                              # espaço entre questões e cartão
FIDUCIAL = 5.0                                   # quadrados pretos de canto
LINHAS_POR_COLUNA = 3
MAX_COLUNAS = 3                                  # até 9 questões por página
COL_LARGURA = 50.0
COL_GAP = 8.0
NUM_LARGURA = 13.0                               # coluna do número da questão
CAIXA = 6.0                                      # lado do quadrado de marcação
PASSO_CAIXA = 9.0                                # distância entre quadrados (3 mm livres)
LINHA_ALTURA = 8.5
TITULO_ALTURA = 7.0                              # linha do título
CABECALHO_GRADE = 7.0                            # linha "Questão A B C D"
LETRAS = ("A", "B", "C", "D")

QR_LADO = 26.0                                   # QR com margem de isolamento incluída


def retangulo_cartao():
    """(x, y, largura, altura) do bloco do cartão."""
    return MARGEM_X, MARGEM_BASE, LARGURA_UTIL, CARTAO_H


def centros_fiduciais():
    """Centros dos 4 quadrados de canto: TL, TR, BR, BL."""
    x, y, w, h = retangulo_cartao()
    m = FIDUCIAL / 2
    return [(x + m, y + h - m), (x + w - m, y + h - m),
            (x + w - m, y + m), (x + m, y + m)]


def caixas_da_pagina(numeros):
    """Para a lista de números de questão de UMA página, devolve
    {numero: {"A": (x, y, lado), ...}} e a posição do texto do número."""
    if len(numeros) > LINHAS_POR_COLUNA * MAX_COLUNAS:
        raise ValueError(f"Mais de {LINHAS_POR_COLUNA * MAX_COLUNAS} questões começam "
                         "na mesma página: reduza o tamanho da fonte ou divida a prova.")
    x0, y0, w, h = retangulo_cartao()
    ncol = max(1, -(-len(numeros) // LINHAS_POR_COLUNA))
    total = ncol * COL_LARGURA + (ncol - 1) * COL_GAP
    inicio_x = x0 + (w - total) / 2
    topo_grade = y0 + h - 2 - TITULO_ALTURA - CABECALHO_GRADE  # abaixo da linha "A B C D"
    saida = {}
    for i, n in enumerate(numeros):
        col, lin = divmod(i, LINHAS_POR_COLUNA)
        cx = inicio_x + col * (COL_LARGURA + COL_GAP)
        cy = topo_grade - (lin + 1) * LINHA_ALTURA
        caixas = {}
        for j, letra in enumerate(LETRAS):
            bx = cx + NUM_LARGURA + j * PASSO_CAIXA
            caixas[letra] = (bx, cy + (LINHA_ALTURA - CAIXA) / 2, CAIXA)
        saida[n] = {"caixas": caixas, "numero_xy": (cx + 1, cy + LINHA_ALTURA / 2), "coluna_x": cx}
    return saida, ncol, inicio_x, topo_grade
