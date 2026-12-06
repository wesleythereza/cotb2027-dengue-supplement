# Material suplementar anônimo — versão 12

**Corpus corrente: 507 publicações. Pacote completo: `COTB2027_Dengue_suplemento_v12.zip` (39 arquivos).**

No espelho anônimo, use **Download repository as ZIP**, extraia o repositório e depois extraia o pacote v12. Clicar diretamente em um arquivo ZIP no espelho pode exibir seu conteúdo binário. No GitHub, utilize o download do arquivo.

## Atualização editorial v12

Conclusão ampliada e referência 23 anonimizada adicionada ao artigo curto inicial, aceito e apresentado como pôster, aguardando os anais. Dados identificadores omitidos para avaliação cega; não há DOI inventado. As 22 referências anteriores foram preservadas. Dados e cálculos continuam na versão v11 (507 estudos); nenhuma mudança analítica nesta etapa.

## Alterações verificáveis

- [Decisões e extração dos seis candidatos](decisoes_seis_candidatos_v11.csv): E506–E511 incluídos após leitura dos resumos integrais da editora, conforme regra autorizada pelo responsável. Nenhum desses seis aguarda decisão.
- [Corpus corrente](corpus_v11.csv): 507 registros, preservando campo a campo os 501 anteriores.
- [Comparação v10–v11](comparacao_v10_v11.csv): contagens e testes antes/depois.
- No pacote completo: critérios, emenda retrospectiva, instrumento AQ, logs, matrizes bibliográficas e de afirmações, triagens, tabelas 2×2, script e manifesto SHA-256.

ClimateSmart integra dengue, malária e leptospirose, por isso é incluído como Múltiplas. RMSE/SMAPE apresentados no resumo são de malária; SUS é usabilidade. Essas medidas são documentadas, sem atribuir desempenho à dengue. Os modelos com variáveis clínicas e desfechos agregados não são automaticamente prognóstico individual. Regularização em grafo não é rede neural em grafo.

## Resultados e reprodução

324 publicações de COVID-19, 119 de dengue, 46 de influenza e 18 de múltiplas doenças. Os contrastes clima–dengue, buscas–influenza e mobilidade–COVID-19 persistem após Holm e nas sensibilidades, inclusive sem os seis novos e sem ClimateSmart. Execute `python recalculate.py` dentro do pacote extraído: usa apenas Python 3 padrão, sem rede.

## Alcance

Um avaliador humano com apoio de IA, sem segundo pesquisador humano ou dupla extração independente. As seis decisões seguem uma regra explicitada retrospectivamente pelo responsável; sua execução assistida não é uma segunda leitura humana independente. Há 89 estados herdados de leitura integral e 418 de resumo (412 herdados e seis novos). A grade AQ cobre somente os 65 iniciais, não os 442 adicionais.

Cobertura parcial em PubMed/SciELO, ACM via proxy e buscas sobrepostas impedem reivindicar exaustividade ou fluxo global deduplicado. Associações são exploratórias, com correção por conjunto de testes; não demonstram superioridade preditiva ou efetividade sanitária. A versão ampliada é incremental em relação à versão curta apresentada como pôster, cujos anais ainda não foram publicados conforme informado. O recorte multidoença já aparece em revisões anteriores.

Arquivos v10/v8.2 e arquivos soltos antigos são **históricos**; não substituem o corpus v11 e o pacote v12. A publicação deste material não constitui submissão ao evento.
