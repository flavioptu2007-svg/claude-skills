---
name: provas-historia-cartao-respostas
description: Criar, adaptar e diagramar provas de História com identificação da disciplina, cartão de respostas integrado às questões com alternativas A–D em espaço reduzido, correção assistida por leitura de foto/câmera de celular e seleção entre três cabeçalhos escolares originais. Usar quando o usuário pedir uma prova, avaliação, simulado, gabarito visual, correção por imagem ou modelo escolar específico.
---

# Provas de História com cartão de respostas integrado

## Objetivo
Produzir avaliações de História prontas para impressão e correção visual por celular, mantendo rigor histórico, legibilidade e identidade institucional. O cartão de respostas fica integrado à própria prova, sem folha separada, e registra uma alternativa entre A, B, C e D para cada questão.

## Decisão inicial
1. Identificar série/ano, tema ou habilidades, quantidade de questões, tipo de arquivo e escola selecionada.
2. Confirmar qual dos três cabeçalhos deve ser aplicado: Escola 1, Escola 2 ou Escola 3.
3. Procurar o arquivo original do cabeçalho correspondente entre os anexos/arquivos do usuário.
4. Se a escola não for informada ou o cabeçalho não existir, pedir a seleção ou o arquivo; não inventar, redesenhar ou substituir o cabeçalho.
5. Identificar se o usuário quer somente a prova, prova + gabarito do professor, ou também uma versão de correção.
6. Se conteúdo, ano ou quantidade de questões não forem informados, declarar hipóteses ou solicitar apenas os dados indispensáveis.

## Regra inviolável dos cabeçalhos
- Tratar cada cabeçalho original como ativo protegido.
- Usar o cabeçalho da escola selecionada sem alterar texto, logotipo, brasão, cores, proporções, ordem, acentuação, margens internas ou informações institucionais.
- Não corrigir ortografia, atualizar telefone, trocar nome da escola, redigitar o conteúdo ou recriar a arte com texto editável.
- Preservar o arquivo original em camada/imagem ou inserir o PDF/DOCX original como bloco não editado; acrescentar somente o conteúdo da prova abaixo dele.
- Cabeçalho em baixa resolução: pedir versão melhor ou manter o original e avisar a limitação; nunca "melhorar" alterando o desenho.
- Não misturar elementos de escolas diferentes.
- Registrar internamente a seleção com identificador inequívoco: `escola_1`, `escola_2` ou `escola_3`.

## Fluxo principal

### 1. Planejar a avaliação
Definir: ano/série e turma; unidade temática, objeto de conhecimento e habilidades BNCC/CRMG quando fornecidos; quantidade e valor das questões; dificuldade e equilíbrio entre localização, fontes, temporalidade, mudança/permanência, causa/consequência, comparação e argumentação; escola selecionada e arquivo do cabeçalho; formato final (DOCX, PDF ou ambos).

Questões objetivas: quatro alternativas identificadas exatamente por `A)`, `B)`, `C)` e `D)`. Evitar alternativas de comprimento muito desigual, pistas gramaticais, dupla resposta correta ou conteúdo não trabalhado.

### 2. Criar as questões
1. Numerar sequencialmente.
2. Escrever comando claro e adequado à série.
3. Incluir texto, fonte, mapa, imagem ou tabela somente quando contribuírem para o raciocínio histórico.
4. Fornecer quatro alternativas, com uma única resposta defensável.
5. Distribuir a posição correta entre A–D, sem padrão previsível.
6. Manter linguagem inclusiva e historicamente responsável.
7. Separar o gabarito do arquivo destinado aos estudantes.

Não revelar o gabarito na prova do aluno. Gabarito do professor em arquivo/seção separada e identificada.

### 3. Inserir o cartão integrado
Cartão compacto, de alto contraste, legível por câmera de celular. Pode aparecer no rodapé de cada página (questões daquela página) ou em faixa lateral/rodapé contínuo, desde que associado visualmente à numeração.

```
Questão | A | B | C | D
   01   | □ | □ | □ | □
```

Regras de diagramação:
- repetir o número da questão no cartão, com zero à esquerda quando melhorar o alinhamento;
- letras A–D sempre na mesma ordem;
- quadrados vazios com contorno preto, sem preenchimento cinza;
- área suficiente para marcar sem atingir a célula vizinha;
- contraste forte; fonte sem serifa; sem linhas excessivamente finas, cores dependentes ou ícones decorativos;
- margem branca ao redor do cartão; não tocar a borda da página;
- nenhuma linha do cartão quebrada entre páginas;
- repetir cabeçalho A–D em cada bloco;
- instrução curta: "Marque uma única alternativa por questão."

O cartão é registro de resposta, não gabarito: todos os quadrados vazios na versão do aluno.

### 3.1. QR Code de identificação
QR em área fixa (preferencialmente canto superior direito, abaixo ou ao lado do cabeçalho), sem cobrir o cabeçalho nem reduzir o cartão. Codifica apenas metadados não pessoais:

```json
{"schema":"historia-prova-v1","prova_id":"HIST-2026-001","escola_id":"escola_1","disciplina":"História","versao":"aluno","questoes":10,"alternativas":["A","B","C","D"]}
```

Regras:
- identificador único e estável por modelo/versão;
- manter `escola_id`, disciplina, versão, nº de questões e alternativas;
- nunca incluir nome do estudante, turma individual, nota, gabarito ou dado pessoal;
- alto contraste, margem de isolamento, tamanho legível por celular;
- não sobrepor logotipo, brasão, texto do cabeçalho ou linhas do cartão;
- legenda curta: "Identificação da prova para correção";
- testar a decodificação antes de entregar;
- QR é apoio de identificação, nunca substitui a leitura visual do cartão.

QR ilegível: continuar só se a prova puder ser identificada com segurança por título, versão e estrutura; caso contrário, pedir a página original ou foto melhor.

### 4. Montar o documento
1. Cabeçalho original selecionado no topo, conforme o arquivo-fonte.
2. Abaixo: título da avaliação, série/turma, data e campos do estudante, se solicitados ou compatíveis com o cabeçalho.
3. Distribuir questões e cartão sem reduzir o corpo do texto a ponto de prejudicar a leitura.
4. Evitar questão sem seu cartão na mesma página quando isso gerar dúvida de associação.
5. Paginação e rodapé neutros, sem invadir o cabeçalho.
6. Versão do aluno e, se solicitada, versão do professor com gabarito separado.

### 5. Validar antes de entregar
Revisão visual do PDF em 100% e em visualização de celular:
- só a escola escolhida está representada;
- cabeçalho visualmente idêntico ao original;
- todas as questões com exatamente quatro alternativas A–D;
- cada questão aparece uma única vez no cartão; nenhum número faltando ou duplicado;
- quadrados vazios na prova do aluno; espaço para marcação sem sobreposição;
- cartão não cortado, comprimido ou deslocado;
- questões, alternativas, imagens, tabelas e acentos intactos;
- gabarito do professor confere com as questões;
- leitura por celular possível sem zoom extremo.

Correção por foto: recomendar página inteira, iluminação uniforme, sem sombra/reflexo. Não afirmar que a leitura é automática ou infalível.

### 6. Corrigir pela câmera do celular
1. Confirmar que a foto contém a página inteira ou apontar páginas ausentes.
2. Corrigir perspectiva, rotação e contraste apenas para leitura.
3. Decodificar o QR antes do cartão; conferir escola, disciplina, versão, nº de questões e alternativas.
4. QR divergente (outra escola, versão ou quantidade): interromper e pedir confirmação.
5. Localizar o cartão pelo título, sequência numérica e colunas A–D.
6. Para cada questão, identificar a única célula marcada: `questão → alternativa`.
7. Classificar a leitura: clara, ambígua, sem marcação ou múltipla marcação.
8. Não inferir alternativa com duas células marcadas, marca fora do quadrado ou imagem ilegível.
9. Casos ambíguos: pedir nova foto ou marcar para revisão humana; nunca convertê-los silenciosamente em erro ou acerto.
10. Comparar com o gabarito fornecido pelo professor. Sem gabarito, não inventar: apresentar só a transcrição e solicitá-lo.
11. Entregar tabela com identificação do QR, questão, resposta lida, situação da leitura e resultado (se houver gabarito).
12. Calcular a pontuação só depois de separar respostas claras das pendentes.

```
Questão | Lida | Leitura      | Resultado
01      | C    | clara        | correta
02      | —    | sem marcação | não respondida
03      | B/C  | ambígua      | revisar foto
```

Descrever a operação como leitura assistida pelo agente; decisão humana para marcações duvidosas.

## Formatos e ferramentas
- DOCX/PDF: seguir as skills de documentos disponíveis e preservar o arquivo-fonte do cabeçalho.
- PDF: exportar sem rasterizar o texto principal quando possível; imagens e fontes incorporadas.
- Modelo existente fornecido: editar uma cópia e preservar o original.
- Não produzir PDF/DOCX se o usuário pedir apenas texto ou roteiro, salvo solicitação explícita.

## Estrutura mínima de saída
1. Prova do aluno com o cabeçalho da escola selecionada.
2. Cartão A–D integrado às questões.
3. Gabarito separado, somente se solicitado ou necessário para a versão do professor.
4. Observação breve sobre a escola aplicada e a validação visual realizada.

## Critérios de qualidade
1. Identidade: cabeçalho correto, original e sem alterações.
2. Completude: todas as questões e alternativas presentes.
3. Resposta: uma linha A–D por questão, sem duplicidade.
4. Legibilidade: texto e células legíveis em papel e celular.
5. Usabilidade: marcação rápida, clara e sem ambiguidade.
6. Rigor: conteúdo histórico adequado, sem anacronismos evitáveis.
7. Consistência: numeração, gabarito e cartão conferem.
8. Integridade: exportação não cortou, deslocou ou reformatou elementos.

Se algum critério falhar, corrigir e revisar novamente antes da entrega.

## Perguntas mínimas quando faltarem dados
Em uma única mensagem, quando possível:
- escola: 1, 2 ou 3;
- arquivo original do cabeçalho escolhido;
- ano/série e tema/conteúdo;
- quantidade de questões;
- formato de entrega;
- se deseja gabarito do professor.
