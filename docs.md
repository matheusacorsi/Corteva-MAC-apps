# Smart Randomizer – Documentação

## 1. Para que serve

Antes de instalar um ensaio, muitas vezes já se avalia cada parcela: contagem de plantas, de pragas ou de plantas daninhas, NDVI, severidade inicial, estande etc. Essas diferenças entre parcelas existem antes de qualquer tratamento. Se, por azar do sorteio, um tratamento cair nas parcelas mais infestadas ou mais vigorosas, a comparação entre tratamentos fica distorcida e o erro experimental aumenta.

A ferramenta usa essa **avaliação prévia** para propor uma casualização em que os tratamentos começam em condições equivalentes (**balanço**) e, no DBC, em que os blocos agrupam parcelas parecidas (**controle local**) — sem abrir mão do sorteio, que é o que garante a validade da análise estatística.

## 2. Passo a passo

1. **Dados.** Carregue uma planilha (Excel ou CSV) ou cole os dados copiados do Excel (Ctrl+C / Ctrl+V, com a linha de cabeçalho; vírgula decimal é aceita). O botão **"Baixar planilha modelo"** fornece um arquivo com duas abas:
   - **Dados**: colunas `Parcela`, `Linha`, `Coluna`, `Bloco`, `Tratamento` e uma coluna por variável da avaliação prévia (ex.: `Contagem_previa`, `NDVI`);
   - **Instruções**: descrição de cada coluna e do preenchimento.
2. **Colunas.** Indique o papel de cada coluna: parcela, posição (linha/coluna), bloco e tratamento originais e as variáveis da avaliação prévia. Apenas a parcela e ao menos uma variável são indispensáveis; o restante pode ser deduzido (seção 3).
3. **Configuração.** Pesos e escala das variáveis, método (otimização ou re-randomização), critério, dispersão, vizinhança, semente, a preferência por manter o bloco 100 sequencial e, se desejar, a testemunha com infestação mínima.
4. **Resultados.** Todos os cenários são calculados e comparados; escolha um para ver mapas, gráficos e métricas e baixar o relatório PDF, o Excel do croqui e o CSV da randomização (seção 9).

## 3. Numeração das parcelas e nº de tratamentos

Segue a convenção de campo: a centena indica o bloco (100, 200, 300…) e a unidade, a ordem da parcela no bloco (101, 102, 103…). Assim, 103 é a terceira parcela do bloco 1 e 202 a segunda do bloco 2. Essa numeração é detectada automaticamente: quando a coluna de bloco ou a posição não são informadas, a ferramenta as deduz dos números das parcelas (opção **"Serpentina"** se a ordem das parcelas inverte a cada bloco).

O **nº de tratamentos é o nº de parcelas de um bloco** (101 a 108 → 8 tratamentos), salvo quando a coluna de tratamento original é informada.

## 4. Cenários: DIC, DBC e bloco 100 fixo

São montados quatro cenários, combinando delineamento e tratamento do bloco 100:

| Delineamento | Bloco 100 livre | Bloco 100 fixo (101 = T1, 102 = T2…) |
|---|---|---|
| **DIC** (inteiramente casualizado) | cenário 1 | cenário 2 |
| **DBC – blocos atuais** | cenário 3 | cenário 4 |

- **DIC**: cada tratamento pode cair em qualquer parcela. Indicado quando a área é homogênea ou a variação não tem padrão espacial que os blocos captem.
- **DBC – blocos atuais**: mantém os blocos já demarcados e sorteia os tratamentos dentro de cada bloco (cada tratamento uma vez por bloco).
- **Bloco 100 fixo sequencial**: 101 = T1, 102 = T2, 103 = T3… O bloco 100 não é sorteado; os demais blocos (ou parcelas, no DIC) são. A preferência vem **marcada por padrão** quando o bloco 100 é identificável.

Quando a planilha não tem blocos (nem coluna de bloco, nem numeração 101/201…), só o DIC é proposto. A formação de novos blocos pela ferramenta não é oferecida: é preferível manter os blocos já demarcados no campo e no protocolo.

**Sobre o bloco fixo.** É uma prática comum (facilita a identificação no campo e a demonstração), mas é uma alocação sistemática. Nesse bloco a ordem dos tratamentos coincide com a posição no campo; se houver gradiente ao longo do bloco, ele se confunde com os tratamentos. A ferramenta compensa parcialmente balanceando os outros blocos, e a tabela de cenários mostra o "custo" do bloco fixo (J maior que o do cenário livre). Use-o só quando houver motivo prático.

**Recomendação automática.** Se algum DBC tiver eficiência relativa ≥ 1,10 na avaliação prévia, recomenda-se o DBC; caso contrário, o DIC. A preferência por bloco 100 fixo é respeitada.

### Testemunha com infestação mínima (desligada por padrão)

Em ensaios de inseticida, a eficácia costuma ser calculada por **Henderson-Tilton**, (1 − (Ta·Cb)/(Tb·Ca))·100, ou por **Abbott**, (C − T)/C·100. Se a testemunha cair numa parcela quase sem praga, a razão fica instável ou indefinida e a eficácia daquele bloco se perde.

Ao ativar a opção na configuração, informe o tratamento da testemunha, a variável (ex.: contagem prévia) e o valor mínimo: a testemunha só é sorteada entre as parcelas com valor ≥ mínimo (no DBC, uma por bloco; se algum bloco não tiver parcela elegível, o cenário em DBC não é gerado e a ferramenta lista os blocos). Os demais tratamentos continuam livres e balanceados, e a testemunha é aproximada ao máximo da média dos outros.

**Cuidado de interpretação.** É uma restrição sistemática: quanto mais alto o mínimo, mais a testemunha parte acima dos demais tratamentos. Com isso o Abbott tende a superestimar a eficácia (supõe o mesmo nível inicial), e o Henderson-Tilton, que corrige pela contagem prévia, tende a ser ligeiramente conservador (parcelas escolhidas por estarem altas tendem a cair por regressão à média). Use um mínimo operacional — pressão suficiente para avaliar —, não "as parcelas mais infestadas"; prefira Henderson-Tilton e inclua a contagem prévia como covariável. O resultado mostra a média prévia da testemunha × demais e avisa quando a diferença passa de 0,5 desvio-padrão.

**Precedência sobre o bloco 100 fixo.** Com o bloco 100 fixo, a parcela da testemunha nesse bloco é fixa; se estiver abaixo do mínimo, a ferramenta avisa e recomenda o cenário sem bloco fixo (o mínimo da testemunha tem precedência).

## 5. Como a proposta é gerada

**Padronização.** Cada variável é convertida em escore z (média 0, desvio 1), para que variáveis em unidades diferentes (ex.: larvas/planta e NDVI) sejam comparáveis. Valores ausentes recebem a média da variável (com aviso).

**Critério de desbalanço J.** Para cada variável k, calcula-se a fração da variação total explicada pelos tratamentos, SQ_trat / SQ_total — é o "R² dos tratamentos" na avaliação prévia, diretamente ligado ao F da ANOVA da variável. J é a soma ponderada dessas frações pelos pesos escolhidos (opcionalmente + penalidade por parcelas vizinhas com o mesmo tratamento). J = 0 significa médias de tratamento idênticas na avaliação prévia. Por ser uma fração da variação total, J é comparável entre cenários.

### Escala de balanceamento (reboleiras)

A soma de quadrados eleva os desvios ao quadrado: numa contagem assimétrica, uma ou duas parcelas de reboleira dominam o J. O algoritmo concentra o esforço em compensá-las e o restante das parcelas fica pouco equilibrado. Para cada variável você escolhe a escala:

- original;
- **original + log(x+1)**: as duas escalas ao mesmo tempo, com metade do peso em cada;
- só log(x+1), √x ou postos.

A ferramenta sugere "original + log(x+1)" quando a variável é não negativa e tem assimetria > 1, e avisa parcelas extremas (|z| > 3,5). Numa simulação com contagens binomial negativa e reboleira (48 parcelas, 12 tratamentos):

- balancear só a escala original deixou a escala log e os postos com 40–60% do desbalanço de um sorteio simples;
- balancear só em log piorou a escala original;
- a escala dupla ficou perto do melhor nas três.

Assim, o ensaio fica protegido qualquer que seja a escala da análise depois: médias brutas, % de eficiência, log ou modelos de contagem (Poisson/binomial negativa).

### Balanço da dispersão

J compara só médias: um tratamento poderia receber só parcelas medianas (10, 10, 10, 10) e outro só extremos (0, 0, 20, 20), ambos com média 10 e J = 0. Por isso entra também no critério o desvio padronizado ao quadrado de cada variável, com peso relativo ajustável (**padrão 0,25**). É o equivalente ao objetivo "kplus" do pacote anticlust. Isso iguala também as variâncias dentro dos tratamentos, ajudando o pressuposto de homogeneidade das variâncias. O efeito é pequeno na re-randomização e importante na otimização, que sem esse termo tende a concentrar extremos em alguns tratamentos. A homogeneidade é reportada pelo teste de Levene (Brown–Forsythe) e pela razão entre o maior e o menor desvio-padrão dos tratamentos. O escore 0–1 continua medindo só o balanço das médias.

### Penalidade de vizinhança

A penalidade é a fração de pares de parcelas vizinhas com o mesmo tratamento: nº de pares iguais ÷ nº total de pares vizinhos. Fica, portanto, na mesma escala (0–1) do J. Em simulação, peso 0,3 reduziu cerca de ⅓ dos vizinhos iguais com perda de 3–7% no balanço. Peso 1 reduziu cerca de 60%, mas piorou o balanço em 15–25%. Use valores altos só quando a interferência entre parcelas (deriva, migração de insetos) for a maior preocupação. A vizinhança depende das colunas Linha e Coluna (ou da posição deduzida da numeração).

### Critério de Mahalanobis (opcional)

Quando as variáveis são correlacionadas (ex.: larvas pequenas e larvas totais), a soma ponderada as conta "em dobro". O critério de Mahalanobis descorrelaciona as variáveis antes de somar, dando peso igual a cada fonte independente de variação. A ferramenta avisa quando duas variáveis têm |r| > 0,8.

### Métodos

**Otimização + sorteio (padrão).** Parte de 100 casualizações aleatórias. Em cada uma, um algoritmo de recozimento simulado troca tratamentos entre parcelas (dentro do bloco, no DBC) para reduzir J. Das alocações obtidas, sorteia-se uma entre as 20% melhores. Em seguida, os rótulos dos tratamentos são sorteados entre os grupos de parcelas, de modo que nenhum tratamento é favorecido.

**Re-randomização (alternativa).** Segue Morgan & Rubin (2012). Sorteiam-se muitas casualizações válidas do delineamento (padrão 10 000), calcula-se J de cada uma e **aceitam-se apenas as p_a mais equilibradas** (padrão 1%, ou seja, ~100). A proposta é sorteada ao acaso entre as aceitas. Continua sendo um sorteio, só que restrito a casualizações sem "azar" na avaliação prévia. A casualização é menos restrita e tem fundamentação formal mais simples; use-a quando o protocolo ou a publicação exigir inferência baseada na casualização.

Por que a otimização é o padrão? Simulação com 48 parcelas, 12 tratamentos, DBC e 20 campos:

- Ela reduz o desbalanço muito mais: 0,03 contra 0,32 da re-randomização, em relação a um sorteio simples.
- O ganho continua real quando a avaliação prévia tem erro de amostragem. Com 80% da variância sendo sinal real, o desbalanço real fica em 0,24, contra 0,51 na re-randomização. Com 50%, fica em 0,50 contra 0,67.
- Ainda há casualização de verdade. Dois sorteios independentes coincidem só 25–30% acima do acaso (16% com o bloco 100 fixo).

**Atenção:** o escore e o J mostrados medem o balanço na avaliação prévia *observada*. Se ela tem muito erro de amostragem (poucas plantas avaliadas, contagens baixas), o ganho real sobre o ensaio é menor do que o exibido. Esse ganho real depende de quanto a avaliação prévia prediz a resposta.

**Reprodutibilidade.** Tudo depende de uma semente registrada no relatório: mesma semente + mesmos dados + mesma configuração = mesma proposta.

## 6. Métricas e como interpretá-las

| Métrica | O que mede | Melhor |
|---|---|---|
| J (desbalanço combinado) | Fração da variação da avaliação prévia explicada pelos tratamentos, ponderada entre variáveis | menor |
| Percentil | Posição de J entre as casualizações aleatórias do mesmo delineamento (ex.: 0,5% = mais equilibrada que 99,5% dos sorteios) | menor |
| F e valor-p da variável | ANOVA da avaliação prévia por tratamento (e bloco). É um diagnóstico de balanço, não um teste de hipótese: p alto = tratamentos parecidos | F menor, p maior |
| Maior diferença padronizada | Maior diferença entre médias de dois tratamentos, em desvios-padrão da variável | menor |
| Amplitude e CV das médias | Dispersão das médias de tratamento na unidade original | menor |
| Levene (F e valor-p) | Diferença de dispersão entre tratamentos (Brown–Forsythe, após remover blocos) | F menor, p maior |
| R² dos blocos | Fração da variação da avaliação prévia que fica entre blocos (é removida do erro) | maior |
| Eficiência relativa DBC/DIC | ER = [(b−1)·QM_bloco + b(t−1)·QM_dentro] / [(bt−1)·QM_dentro], com QM_dentro = variação dentro dos blocos na avaliação prévia (como num ensaio em branco; não depende da alocação dos tratamentos). ER = 1,3 indica que o DIC precisaria de ~30% mais repetições para a mesma precisão | maior (> 1) |
| I de Moran residual | Autocorrelação espacial que sobra depois dos blocos (\|I\| perto de 0 = blocos captaram o padrão espacial) | \|I\| menor |
| Vizinhos com o mesmo tratamento | Nº de pares de parcelas adjacentes com o mesmo tratamento (risco de deriva/interferência) | menor |

A **melhoria (%)** compara a proposta com a randomização original da planilha (coluna Tratamento) ou, se não houver original, com uma casualização típica (a de J mediano entre os sorteios). Para R² a diferença é dada em pontos percentuais (p.p.).

**Atenção:** R², ER e Moran são calculados **sobre a avaliação prévia**. O ganho real na variável-resposta depende de quanto ela se correlaciona com a avaliação prévia (o ganho de precisão é proporcional a ρ²). Use variáveis que plausivelmente se relacionem com a resposta (ex.: infestação inicial → controle; estande → produtividade).

## 7. Escore de randomização (0 a 1)

Para quem não quer interpretar cada métrica, o **escore de randomização** resume a qualidade da casualização em um número de 0 a 1: **1 = melhor possível** (tratamentos com médias idênticas na avaliação prévia) e **0 = igual ou pior que um sorteio simples típico**.

**Como é calculado.** Num sorteio simples (DIC), a fração da variação da avaliação prévia que "cai" entre os tratamentos é, em média, exatamente (t − 1)/(n − 1) — por exemplo 11/47 ≈ 0,23 com 12 tratamentos e 48 parcelas. Esse resultado vale para qualquer variável, sem supor normalidade, e serve de régua comum para todos os cenários. Para a casualização avaliada calcula-se a mesma fração (J, sem a penalidade de vizinhança) e o **erro relativo** R = J / [(t − 1)/(n − 1)]. O escore é **1 − R** (limitado a 0).

**O que significa.** Se a resposta do ensaio acompanhar a avaliação prévia, a parte do erro das comparações entre tratamentos causada pelas diferenças iniciais entre parcelas é proporcional a R. Assim, escore 0,80 significa que a casualização eliminou cerca de 80% do erro que um sorteio simples típico deixaria por conta dessas diferenças iniciais.

**Balanço e blocos juntos.** Os blocos entram no escore naturalmente: num DBC, cada tratamento aparece uma vez em cada bloco, então as diferenças entre blocos não desbalanceiam os tratamentos — só sobra a variação dentro dos blocos. Por isso, mesmo um sorteio comum em blocos bem formados já tem escore acima de 0 (em média 1 − 1/ER), e a otimização ou a re-randomização elevam o escore a partir daí.

| Escore | Classificação | Leitura |
|---|---|---|
| ≥ 0,90 | Excelente | tratamentos praticamente idênticos na avaliação prévia |
| 0,75 – 0,90 | Muito boa | desbalanço residual pequeno |
| 0,50 – 0,75 | Boa | metade ou mais do desbalanço de um sorteio simples eliminado |
| 0,25 – 0,50 | Regular | pouco melhor que um sorteio simples |
| < 0,25 | Fraca | equivalente a um sorteio simples típico (ou pior) |

**Cuidados.**

1. As faixas são uma convenção de leitura, não um teste estatístico.
2. O escore mede a casualização em relação à avaliação prévia; o benefício real na variável-resposta é proporcional a quanto ela se relaciona com essa avaliação (com correlação r, o ganho é ≈ r² × escore).
3. Cada casualização tem seu próprio escore (é um sorteio): diferenças pequenas entre cenários (± 0,05) podem ser só acaso. Para escolher o delineamento, a recomendação usa também a eficiência relativa dos blocos.
4. Escores muito próximos de 1 exigem restringir muito o sorteio; os padrões dos métodos são um bom equilíbrio entre balanço e validade.

## 8. Gráficos

- **Mapa do campo antes × depois**: cor = variável, número = tratamento, contorno = blocos.
- **Pontos por tratamento**: cada ponto é uma parcela, o traço é a média; na proposta as médias ficam próximas da média geral.
- **Médias por tratamento / desvio das médias**: distância de cada média de tratamento à média geral, em desvios-padrão.
- **Melhoria por métrica**: ganho da proposta em relação à original (ou à casualização típica).
- **Histograma de referência**: distribuição de J nas casualizações aleatórias, com a original, a típica e a proposta marcadas.

## 9. Saídas (downloads)

**Relatório PDF.** Resumo da proposta (escore, J, percentil), tabela comparativa dos cenários, métricas, mapas do campo antes × depois, médias por tratamento, randomização parcela a parcela, avisos, configuração usada (incluindo a semente) e notas de método. Documenta a casualização para auditoria.

**Excel do croqui.** Planilha pronta para o campo, com as abas:

| Aba | Conteúdo |
|---|---|
| Croqui proposto | Grade linha × coluna com o tratamento de cada parcela, colorida por tratamento, com borda grossa entre blocos |
| Croqui original | Mesma grade com a randomização original (quando informada) |
| Randomização | Lista parcela, bloco, tratamento original e proposto |
| Métricas | Métricas da proposta e da referência |
| Configuração | Parâmetros usados, incluindo semente, método e critério |

Sem coordenadas (Linha/Coluna) na planilha, o croqui é apresentado em lista por bloco.

**CSV da randomização.** Uma linha por parcela: parcela, linha, coluna, bloco e tratamento propostos (e originais, se informados) e as variáveis da avaliação prévia; separador ";" e vírgula decimal, prontos para o Excel em português.

## 10. Como analisar o ensaio depois

- Mantenha no modelo a estrutura usada na casualização (blocos, se DBC) e inclua a avaliação prévia como **covariável (ANCOVA)**. Isso recupera a precisão ganha com o balanço e corrige o desbalanço residual.
- Com re-randomização ou otimização, a ANOVA usual é conservadora (os p-valores tendem a ser maiores que o verdadeiro): as conclusões significativas continuam válidas. Para inferência exata, pode-se usar um teste de aleatorização que reaplique a mesma regra de aceitação (mesma semente e p_a, registradas no relatório).
- No DIC, analise sem efeito de bloco; a numeração 101/201… passa a ser apenas identificação das parcelas.
- Com bloco 100 fixo, registre isso no protocolo/relatório; se houver suspeita de gradiente nesse bloco, avalie a análise com e sem ele.
- Com testemunha com infestação mínima, prefira Henderson-Tilton e mantenha a contagem prévia como covariável (seção 4).

## 11. Limitações e boas práticas

- A ferramenta só equilibra o que foi medido; fatores não avaliados continuam sendo controlados apenas pelo sorteio.
- Use variáveis **pré-aplicação**: variáveis medidas após a aplicação já contêm efeito dos tratamentos e não devem ser usadas para casualizar.
- Prefira poucas variáveis relevantes a muitas variáveis correlacionadas; use Mahalanobis quando forem correlacionadas.
- Fração aceita muito pequena (ex.: < 0,1%) restringe demais a casualização; o padrão de 1% é um bom equilíbrio.
- Blocos devem ter exatamente uma parcela por tratamento (DBC completo); blocos de tamanhos diferentes não são suportados.
- Guarde a semente e o relatório exportado: documentam a casualização para auditoria (BPL/BPE).

## 12. Privacidade

- Os dados carregados ou colados são processados apenas na sessão do navegador/servidor do app, em memória; nada é gravado em disco nem em banco de dados, e tudo é descartado ao encerrar a sessão.
- Ao usar a versão hospedada (Streamlit Community Cloud), os dados trafegam pelos servidores do Streamlit durante a sessão. Se os dados forem sensíveis, execute o app localmente.
- A reprodutibilidade não depende de guardar os dados no app: com a mesma semente, os mesmos dados e a mesma configuração, a mesma proposta é obtida novamente.

## 13. Referências

- Morgan, K. L.; Rubin, D. B. (2012). Rerandomization to improve covariate balance in experiments. *Annals of Statistics* 40(2): 1263–1282.
- Morgan, K. L.; Rubin, D. B. (2015). Rerandomization to balance tiers of covariates. *JASA* 110(512): 1412–1421.
- Li, X.; Ding, P.; Rubin, D. B. (2018). Asymptotic theory of rerandomization in treatment–control experiments. *PNAS* 115(37): 9157–9162.
- Steel, R. G. D.; Torrie, J. H. *Principles and Procedures of Statistics* — eficiência relativa de blocos.
- Banzatto, D. A.; Kronka, S. N. *Experimentação Agrícola*. Jaboticabal: FUNEP.
- Pimentel-Gomes, F. *Curso de Estatística Experimental*. Piracicaba: FEALQ.
- Moran, P. A. P. (1950). Notes on continuous stochastic phenomena. *Biometrika* 37: 17–23.
