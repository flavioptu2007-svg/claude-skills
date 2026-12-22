---
name: provas-historia-cartao-respostas
description: Criar provas de História em PDF com o cabeçalho original da escola, cartão de respostas A–D impresso no rodapé de cada página da própria prova (sem folha separada), QR Code de identificação e correção assistida por foto de celular. Usar quando o usuário pedir prova, avaliação, simulado ou recuperação objetiva com cartão integrado, ou quiser corrigir fotos dessas provas. Para cartão-resposta em folha separada, usar a skill prova-historia-omr.
---

# Provas de História com cartão de respostas integrado

## Objetivo
Produzir avaliações de História prontas para impressão e correção por foto de celular, com rigor histórico, legibilidade e identidade institucional. O cartão fica no rodapé de cada página, com as questões daquela página, e registra uma alternativa A, B, C ou D por questão.

Scripts em `scripts/` (dependências em `scripts/requirements.txt`, mais o `pdftoppm`):

| Script | Faz |
|---|---|
| `gerar_prova.py prova.json --saida out/` | prova do aluno em PDF, layout do cartão, gabarito do professor (PDF + JSON) |
| `validar_prova.py aluno.pdf layout.json --gabarito gabarito.json` | confere QR, cartão, quadrados vazios, numeração, fontes; sai 1 se falhar |
| `ler_cartao.py layout.json fotos... --gabarito gabarito.json --saida conf/` | leitura assistida das fotos, com imagem de conferência |
| `layout.py` | geometria comum do cartão; mudar exige gerar a prova de novo |

Se faltar dependência: `pip install -r scripts/requirements.txt`.

## Decisão inicial
1. Identificar série/ano, tema ou habilidades, quantidade de questões, valor, formato e escola.
2. Confirmar qual cabeçalho aplicar: `escola_1`, `escola_2` ou `escola_3`. A correspondência com as escolas reais é do usuário: pergunte uma vez e registre na conversa; não a deduza.
3. Procurar o arquivo original do cabeçalho entre os anexos/arquivos do usuário.
4. Sem escola informada ou sem o arquivo: pedir. Nunca inventar, redesenhar ou substituir o cabeçalho.
5. Saber se o usuário quer só a prova ou também o gabarito do professor.
6. Faltando dados, perguntar só o indispensável, numa mensagem (lista no fim).

## Regra inviolável dos cabeçalhos
- Cada cabeçalho original é ativo protegido: sem alterar texto, logotipo, brasão, cores, proporções, ordem, acentuação ou dados institucionais.
- Não corrigir ortografia, atualizar telefone, trocar nome, redigitar nem recriar a arte com texto editável.
- `gerar_prova.py` insere o cabeçalho como imagem, só com escala proporcional (até 174 × 42 mm). Aceita PNG/JPG, ou PDF (converte a 1ª página a 300 dpi). DOCX: peça ao usuário o cabeçalho exportado como imagem ou PDF sem edição.
- Resolução abaixo de ~150 dpi na impressão gera aviso: peça versão melhor ou mantenha o original e avise. Nunca "melhorar" o desenho.
- Não misturar elementos de escolas diferentes.
- O repositório desta skill pode ser público: não salve cabeçalhos das escolas nele sem o usuário pedir.

## Fluxo

### 1. Planejar
Definir ano/turma, unidade temática, objeto de conhecimento, quantidade e valor das questões, equilíbrio de habilidades (localização, fontes, temporalidade, mudança/permanência, causa/consequência, comparação, argumentação), escola e formato.

**Código BNCC/CRMG:** só com conferência no documento oficial (código, texto, ano e conteúdo correspondem). Sem conferência, escreva `Código não verificado — não atribuir como definitivo.` Nunca atribua código por aproximação.

### 2. Escrever as questões
1. Numeração sequencial; comando claro e adequado à série.
2. Texto, fonte, mapa, imagem ou tabela só quando ajudam o raciocínio histórico. Imagem só de fonte real e verificável, com autor, data, acervo e link direto do item; a fonte fica abaixo da imagem. Imagem de IA é "ilustração/reconstrução", nunca fonte histórica.
3. Exatamente quatro alternativas, uma única defensável; sem pistas gramaticais nem comprimentos muito desiguais.
4. Letras corretas distribuídas entre A–D, sem padrão previsível (o gerador avisa concentração ou 3 iguais seguidas).
5. Linguagem inclusiva; sem infantilizar EF II, EM ou EJA; sem anacronismo.

### 3. Montar o JSON da prova
```json
{"arquivo_base": "8ALFA_3tri_revolucao_industrial",
 "prova_id": "HIST-2026-0007",
 "escola_id": "escola_1",
 "cabecalho": "/caminho/cabecalho_original.png",
 "titulo": "AVALIAÇÃO TRIMESTRAL DE HISTÓRIA",
 "ano_turma": "8º ano ALFA", "trimestre": "3º trimestre", "valor": 10,
 "professor": "", "versao": "aluno",
 "questoes": [
  {"enunciado": "...", "texto_base": "opcional", "imagem": "opcional.jpg", "fonte": "obrigatória se houver imagem",
   "alternativas": ["...", "...", "...", "..."], "correta": "B",
   "habilidade": "código conferido ou 'Código não verificado'", "dificuldade": "média", "justificativa": "..."}]}
```
- `prova_id`: único e estável por modelo/versão. Mudou uma questão → novo `prova_id`.
- `correta` em todas as questões (gera gabarito) ou em nenhuma.
- Exemplo completo: `exemplos/prova_exemplo.json` (cabeçalho de TESTE, não é escola real).

### 4. Gerar
`python3 scripts/gerar_prova.py prova.json --saida out/` produz:
- `<base>_aluno.pdf` — A4, fontes incorporadas, quadrados vazios, sem gabarito;
- `<base>_layout.json` — geometria do cartão e página de cada questão (sem respostas);
- `<base>_gabarito_professor.pdf` e `<base>_gabarito.json` — só se houver `correta`.

**Versões contra cola:** `--versoes 2` (até 4) gera as versões A, B… com as alternativas embaralhadas em cada questão; a ordem das questões não muda. Cada versão tem seus arquivos (`<base>_VA_aluno.pdf`, `<base>_VB_gabarito.json`…), mostra "Versão X" no topo e leva a letra no QR. A versão A mantém a ordem original. O sorteio é sempre o mesmo para o mesmo `prova_id` e evita gabarito concentrado. Alternativa que depende da posição ("todas as anteriores", "A e B") exige `"fixar_ordem": true` na questão; o gerador avisa quando desconfia. Distribua as versões alternadas na sala.

Layout gerado:
- **Página 1:** cabeçalho original; abaixo, título, componente, ano/turma, valor, Nome, Nº, Data; QR de 26 mm à direita com a legenda "Identificação da prova para correção".
- **Páginas seguintes:** faixa "continuação" com Nome e QR.
- **Cartão no rodapé de cada página:** 4 quadrados pretos de 5 mm nos cantos (referência para a foto), título "CARTÃO DE RESPOSTAS — questões X a Y", linha "Q A B C D" em cada coluna, quadrados de 6 mm com contorno preto de 1,2 pt e 3 mm de espaço livre entre eles, até 3 colunas × 3 linhas (9 questões por página), instrução "Marque uma única alternativa por questão."
- Cada questão fica inteira numa página (não quebra) e aparece no cartão da página onde está.
- QR com metadados não pessoais em chaves curtas, para ficar legível na foto: `{"s":"hp1","id":prova_id,"e":escola_id,"d":"História","v":versao,"q":nº questões,"a":"ABCD","p":página,"n":total}`. Nunca nome, turma individual, nota ou gabarito.

Saída em DOCX: o script gera só PDF. Se o usuário exigir DOCX, avise que o cartão e o QR foram validados no PDF e que a edição em DOCX pode deslocá-los; prefira entregar o PDF.

### 5. Validar antes de entregar
1. `python3 scripts/validar_prova.py <base>_aluno.pdf <base>_layout.json --gabarito <base>_gabarito.json` — tem de terminar em `APROVADA`.
2. Renderize as páginas (`pdftoppm -r 70 -png`) e olhe cada uma: cabeçalho idêntico ao original (compare lado a lado), só a escola escolhida, alternativas e acentos intactos, nada cortado.
3. Conferir o gabarito do professor contra as questões.
Se algo falhar, corrigir e validar de novo. O validador não compara o cabeçalho: isso é revisão visual obrigatória.

### 6. Corrigir por foto do celular
Orientação ao professor: uma foto por página, página inteira com os 4 quadrados pretos do rodapé, luz uniforme, sem sombra forte nem reflexo.

1. `python3 scripts/ler_cartao.py <base>_layout.json foto1.jpg foto2.jpg ... --gabarito <base>_gabarito.json --saida conf/`
   - Aceita também uma **pasta** de fotos (ex.: baixadas do WhatsApp) ou o **PDF da copiadora/scanner** (uma página por imagem).
   - Com `--saida`, grava `leitura.json`, `resultado.csv` (ponto e vírgula; abre no Excel e no Google Planilhas) e as imagens de conferência.
   - Prova com versões: use o layout e o gabarito **da versão impressa no topo** da prova do aluno.
2. O script decodifica o QR primeiro. QR de outra prova, escola, versão ou nº de questões → interrompe; gabarito de outra versão → recusa; pedir confirmação. QR ilegível → pedir foto melhor; só use `--pagina N` se a prova for identificada com segurança por título e estrutura.
3. Sem os 4 quadrados do cartão → pedir nova foto.
4. Cada questão sai como `clara`, `sem marcação`, `múltipla marcação` ou `ambígua`. Só `clara` é comparada com o gabarito; as demais vão para **revisão humana**, nunca viram erro ou acerto em silêncio.
5. **Abra e olhe cada `conf/*_conferencia.png`** (verde = marcado, laranja = dúvida). Confirme as leituras claras visualmente e descreva as pendentes ao professor.
6. Sem gabarito do professor: só transcrever as respostas e pedir o gabarito. Nunca deduzir.
7. A nota só é calculada quando não há pendências; com pendência, sai "pendente".

Formato da entrega:
```
Questão | Lida | Leitura           | Resultado
01      | C    | clara             | correta
05      | —    | sem marcação      | não respondida
07      | B/C  | múltipla marcação | revisar
```
Descreva como "leitura assistida pelo agente", nunca como correção automática ou infalível.

## Limites conhecidos
- Testado com fotos **simuladas** (perspectiva, rotação, sombra, desfoque, ruído, JPEG): 60 fotos, 160 marcações, nenhuma leitura errada. Ainda não testado com fotos reais de celular: nas primeiras correções, confira todas as leituras na imagem de conferência.
- Marca em X ou risco fraco pode ir para revisão em vez de leitura clara (por segurança).
- Foto de lado ou de cabeça para baixo é endireitada pela orientação do QR (aviso "Foto girada"). Com QR ilegível e `--pagina`, não há como conferir a orientação: peça a foto em pé.
- A mesma página fotografada duas vezes com leituras diferentes vira "conflito entre fotos" e vai para revisão.
- Mais de 9 questões começando na mesma página dá erro: aumente o texto das questões ou divida a prova.
- Precisa de `pdftoppm` para validar e para cabeçalho em PDF.

## Testes
- `python3 tests/test_ponta_a_ponta.py` — gera, valida, simula aluno + foto e confere bloqueios (outra prova, rodapé cortado, JSON inválido), foto girada 90°/180°/270°, conflito entre fotos repetidas, versões A/B (gabarito embaralhado certo, versão trocada recusada, título longo sem cobrir o QR) e PDF escaneado → CSV.
- `python3 tests/estresse.py 10 1.6` — 10 rodadas de fotos aleatórias com distorção 60% maior; sai 1 se houver leitura clara errada.
Rode os dois depois de mudar qualquer script ou `layout.py`.

## Entrega mínima
1. `*_aluno.pdf` com o cabeçalho da escola selecionada e cartão integrado.
2. Gabarito do professor separado, se pedido.
3. Uma linha dizendo qual escola foi aplicada e o resultado da validação (script + revisão visual).

## Critérios de qualidade
Identidade (cabeçalho original, sem alteração) · Completude (todas as questões e 4 alternativas) · Resposta (uma linha A–D por questão, sem duplicidade) · Legibilidade (papel e celular) · Usabilidade (marcação rápida e sem ambiguidade) · Rigor (conteúdo histórico correto, código BNCC conferido ou marcado como não verificado) · Consistência (numeração, gabarito e cartão conferem) · Integridade (nada cortado ou deslocado).

## Perguntas mínimas quando faltarem dados
Numa única mensagem:
- escola (`escola_1`, `escola_2` ou `escola_3`) e qual escola real é;
- arquivo original do cabeçalho (imagem ou PDF);
- ano/turma e tema ou habilidades;
- quantidade e valor das questões;
- se quer o gabarito do professor.
