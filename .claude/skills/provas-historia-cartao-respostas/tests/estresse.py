#!/usr/bin/env python3
"""Mede a leitura em N fotos simuladas com sementes diferentes.
Uso: python3 tests/estresse.py [N] [severidade]
Conta como ERRO GRAVE qualquer leitura "clara" com letra diferente da marcada
(isso daria acerto/erro falso). Falhas de localização só pedem nova foto."""
import json, os, sys, tempfile
import cv2
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_ponta_a_ponta as T
import ler_cartao

N = int(sys.argv[1]) if len(sys.argv) > 1 else 20
SEV = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
cont = {"fotos": 0, "sem_localizar": 0, "qr_ilegivel": 0, "erro_grave": 0, "claras_certas": 0, "revisao": 0}
with tempfile.TemporaryDirectory() as tmp:
    spec, base = T.gerar(tmp)
    layout = json.load(open(base + "_layout.json", encoding="utf-8"))
    paginas = T.renderizar(base + "_aluno.pdf", tmp)
    for semente in range(N):
        T.RNG = np.random.default_rng(1000 + semente)
        for p, caminho in enumerate(paginas, 1):
            img = Image.open(caminho).convert("RGB")
            marcadas = {}
            for num, caixas in layout["por_pagina"][str(p)].items():
                letra = "ABCD"[T.RNG.integers(4)]
                T.marcar(img, caixas[letra], "cheio")
                marcadas[int(num)] = letra
            f = os.path.join(tmp, "f.jpg")
            cv2.imwrite(f, T.foto_celular(img, SEV))
            r = ler_cartao.processar(f, layout)
            cont["fotos"] += 1
            if r.get("erro"):
                cont["qr_ilegivel" if "QR" in r["erro"] else "sem_localizar"] += 1
                continue
            for n, l in r["leituras"].items():
                if l["leitura"] == "clara":
                    if l["lida"] == marcadas[n]:
                        cont["claras_certas"] += 1
                    else:
                        cont["erro_grave"] += 1
                else:
                    cont["revisao"] += 1
print(json.dumps(cont, ensure_ascii=False))
sys.exit(1 if cont["erro_grave"] else 0)
