"""Casos de correção em que o professor precisa revisar antes de dar nota."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import ler_cartao  # noqa: E402

LAYOUT = {"prova_id": "teste", "questoes": 1, "por_pagina": {"1": {"1": {}}}}
GABARITO = {"prova_id": "teste", "valor": 10, "respostas": ["A"]}


def foto(nome, lida="A", leitura="clara"):
    return {"arquivo": nome, "leituras": {1: {"lida": lida, "leitura": leitura}}}


class TestRevisao(unittest.TestCase):
    def test_duplicatas_nao_escolhem_a_ultima_foto(self):
        for letras in ("AB", "BA", "AA"):
            with self.subTest(letras=letras):
                fotos = [foto(str(i), letra) for i, letra in enumerate(letras)]
                tabela, resumo = ler_cartao.consolidar(fotos, LAYOUT, GABARITO)
                self.assertEqual(tabela[0]["resultado"], "revisar")
                self.assertEqual(resumo["revisar"], [1])
                self.assertEqual(resumo["acertos_claros"], 0)
                self.assertIn("pendente", resumo["nota"])

    def test_sem_marcacao_pede_revisao(self):
        tabela, resumo = ler_cartao.consolidar([foto("1", "—", "sem marcação")], LAYOUT, GABARITO)
        self.assertEqual(tabela[0]["resultado"], "não respondida")
        self.assertEqual(resumo["revisar"], [1])
        self.assertIn("pendente", resumo["nota"])

    def test_foto_recusada_bloqueia_nota_mesmo_com_pagina_completa(self):
        erro = {"arquivo": "2.jpg", "erro": "QR de outra prova"}
        _, resumo = ler_cartao.consolidar([foto("1"), erro], LAYOUT, GABARITO)
        self.assertIn("pendente", resumo["nota"])
        self.assertTrue(resumo["pendencias"])

    def test_nota_normal_e_transcricao_sem_gabarito(self):
        for letra, nota in (("A", 10), ("B", 0)):
            _, resumo = ler_cartao.consolidar([foto("1", letra)], LAYOUT, GABARITO)
            self.assertEqual(resumo["nota"], nota)
        _, resumo = ler_cartao.consolidar([foto("1")], LAYOUT)
        self.assertNotIn("nota", resumo)

    def test_alerta_de_pagina_manual_pede_confirmacao(self):
        manual = dict(foto("1"), alertas=["QR ilegível"])
        _, resumo = ler_cartao.consolidar([manual], LAYOUT, GABARITO)
        self.assertIn("pendente", resumo["nota"])

    def test_gabarito_incompleto_ou_invalido(self):
        for respostas in ([], [""], ["AB"], ["E"], ["A", "B"], None):
            with self.subTest(respostas=respostas), self.assertRaises(ValueError):
                ler_cartao.consolidar([foto("1")], LAYOUT, dict(GABARITO, respostas=respostas))
        with self.assertRaises(ValueError):
            ler_cartao.consolidar([foto("1")], LAYOUT, dict(GABARITO, prova_id="outra"))

    def test_saida_quando_todas_as_fotos_falham(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            layout = pasta / "layout.json"
            layout.write_text(json.dumps(LAYOUT), encoding="utf-8")
            saida = pasta / "conf"
            r = subprocess.run([sys.executable, str(SCRIPTS / "ler_cartao.py"), str(layout),
                                str(pasta / "inexistente.png"), "--saida", str(saida)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            dados = json.loads((saida / "leitura.json").read_text(encoding="utf-8"))
            self.assertEqual(dados["resumo"]["revisar"], [1])


if __name__ == "__main__":
    unittest.main()
