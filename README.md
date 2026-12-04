# Anúncios do Super Bowl LX e as buscas no Google

**Pergunta:** um anúncio no Super Bowl aumenta de fato as buscas pela marca? Quanto, e por quanto tempo?

Estudo causal com dados do Google Trends para cinco marcas que estrearam no Super Bowl LX (8 de fevereiro de 2026): Rippling, Base44, Genspark, Tecovas e Liquid I.V. Cada uma é comparada com 3 ou 4 concorrentes da mesma categoria que não anunciaram no jogo. Usei dois estimadores padrão (diferenças em diferenças e controle sintético) e testei a significância com placebos no tempo.

[Relatório com os resultados](https://lucasnvieira.github.io/super-bowl-ads-2026/) · [English below](#english)

## O que encontrei

- **As cinco marcas saltam no dia seguinte ao jogo.** O aumento mediano foi de +130% sobre a linha de base de cada marca: Rippling +41%, Base44 +141%, Tecovas +130%, Liquid I.V. +120% e Genspark +2107%. A Genspark partiu de 1,5 ponto do Trends e chegou a 34. Diferenças em diferenças e controle sintético dão números parecidos.
- **O pico cai em 9 de fevereiro, não no dia 8.** O Trends registra dias em UTC, e o jogo começou às 23h30 UTC do dia 8. O efeito estimado no dia 8 fica entre −14% e +39%, dentro da variação normal.
- **Na maioria das marcas, o efeito dura um dia.** Na média dos 7 dias a partir do jogo, o efeito cai para entre +17% e +36% (sem a Genspark). A Rippling, um software de RH, é a única com sinal de efeito mais longo.
- **Nenhuma das 71 datas sem jogo produziu um efeito tão grande.** Isso vale para as cinco marcas. Como o menor p possível com 71 placebos é 0,014, a correção de Holm para cinco marcas deixa cada p individual em 0,069. A evidência forte é o teste conjunto (p = 0,014).

Todos os números saem de [`analysis/numbers.md`](analysis/numbers.md), gerado por `analysis/run.py`.

## Métodos

Sigo os capítulos 8 e 9 de *Causal Inference in Python* (Matheus Facure). Antes de tudo, cada série é dividida pela sua média dos 35 dias anteriores (4/jan a 7/fev), então todas começam em 100%.

| Etapa | O que faz | Onde |
|---|---|---|
| Diferenças em diferenças | variação do anunciante menos a variação média dos controles, dia a dia | `src/sbads.py`, `did_effect` |
| Controle sintético | pesos positivos que somam 1, ajustados no período anterior | `src/sbads.py`, `synth_weights` |
| Placebos no tempo | o mesmo estimador em 71 datas sem jogo; p = posição do efeito real | `src/sbads.py`, `placebo_test` |
| Teste conjunto | média dos efeitos padronizados das 5 marcas contra a mesma média em cada data de placebo | `analysis/run.py` |
| Robustez | 21 e 56 dias de base, retirada de um controle por vez, transbordamento nos controles | `analysis/run.py` |

```python
# Controle sintético canônico: pesos >= 0 que somam 1
res = minimize(lambda w: np.sum((y_pre - Y_pre @ w) ** 2), w0,
               bounds=[(0, 1)] * k,
               constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1}])
```

Os testes em `tests/` geram painéis simulados com efeito conhecido e conferem que os dois estimadores o recuperam, que o teste de placebo detecta um efeito grande e não acusa efeito quando não há, e que a diferença em diferenças é igual ao coeficiente de uma regressão com efeitos fixos de marca e de data (statsmodels). O GitHub Actions roda esses testes a cada push.

## Limitações

- **Tendências paralelas não se testam.** Nos 14 dias antes do jogo, 8 de 70 pontos ficam fora da faixa de 90% dos placebos (o acaso daria 7). Isso é compatível com a hipótese, mas não a prova. Como as séries estão em % da linha de base, a hipótese é proporcional.
- **Com um anunciante por grupo, não há erro-padrão por cluster nem bootstrap por unidade.** O p vem da posição do efeito entre 71 datas falsas e tem piso de 0,014. Placebos entre marcas dariam no máximo 5 comparações (p mínimo de 0,2) e servem só como checagem.
- **Transbordamento e antecipação** (o anúncio da Rippling saiu em 26 de janeiro) tendem a subestimar o efeito.
- **As marcas não foram sorteadas.** Escolhi estreantes com nome inequívoco e concorrentes sem anúncio. Não dá para generalizar para todos os anunciantes.
- **Busca não é venda.** E os valores do Trends são inteiros, amostrados e com ruído adicionado pelo Google.
- **O teste conjunto foi definido depois de ver os resultados por marca.** Uma média simples de percentuais ficaria dominada pela Genspark, por isso padronizei cada efeito pela variação dos placebos da própria marca.

## Como reproduzir

Os dados do Google Trends podem ser usados com a citação "Data source: Google Trends", mas os termos não permitem coleta automática. Por isso as exportações são feitas à mão e não ficam no repositório.

1. Abra cada link abaixo (EUA, diário, de 1/dez/2025 a 31/mar/2026) e baixe o CSV do gráfico "Interesse ao longo do tempo":
   - [Rippling, Gusto, Deel, Paychex, Justworks](https://trends.google.com/trends/explore?date=2025-12-01%202026-03-31&geo=US&q=Rippling,Gusto,Deel,Paychex,Justworks)
   - [Base44, Genspark, Lovable, Replit, Perplexity](https://trends.google.com/trends/explore?date=2025-12-01%202026-03-31&geo=US&q=Base44,Genspark,Lovable,Replit,Perplexity)
   - [Tecovas, Ariat, Boot Barn, Lucchese, Justin Boots](https://trends.google.com/trends/explore?date=2025-12-01%202026-03-31&geo=US&q=Tecovas,Ariat,Boot%20Barn,Lucchese,Justin%20Boots)
   - [liquid iv, LMNT, Pedialyte, Nuun, Electrolit](https://trends.google.com/trends/explore?date=2025-12-01%202026-03-31&geo=US&q=liquid%20iv,LMNT,Pedialyte,Nuun,Electrolit)
2. Coloque os quatro arquivos em `data/raw/`, com qualquer nome. O código reconhece cada grupo pelos termos do cabeçalho.
3. Rode:

```bash
pip install -r requirements.txt
pytest -q tests
python analysis/run.py
```

O Trends trabalha com uma amostra das buscas, então uma nova exportação pode dar números um pouco diferentes dos daqui (exportações de 4 de dezembro de 2026).

## Estrutura

```
src/sbads.py          estimadores, placebos e leitura das exportações
analysis/run.py       roda o estudo e gera numbers.md e app/data.js
analysis/numbers.md   todos os números citados
tests/                testes com dados simulados
app/                  relatório publicado no GitHub Pages (PT e EN)
```

---

Data source: Google Trends. Sem vínculo com o Google, a NFL ou as marcas citadas.

Usei o Claude Code como ferramenta para escrever o código e revisar o texto. Eu defini o tema e a pergunta, orientei o trabalho e revisei os resultados.

---

<a id="english"></a>

# Super Bowl LX ads and Google searches

**Question:** does a Super Bowl ad actually raise searches for the brand? By how much, and for how long?

A causal study with Google Trends data on five brands that made their Super Bowl debut at Super Bowl LX (February 8, 2026): Rippling, Base44, Genspark, Tecovas and Liquid I.V. Each one is compared with 3 or 4 rivals in the same category that did not advertise during the game. I used two standard estimators (difference-in-differences and synthetic control) and placebo dates for inference.

[Report with the results](https://lucasnvieira.github.io/super-bowl-ads-2026/en/)

## Findings

- **All five brands jump the day after the game.** The median lift was +130% over each brand's own baseline: Rippling +41%, Base44 +141%, Tecovas +130%, Liquid I.V. +120% and Genspark +2107%. Genspark went from 1.5 Trends points to 34. Difference-in-differences and synthetic control give similar numbers.
- **The spike lands on February 9, not the 8th.** Trends reports days in UTC, and kickoff was 23:30 UTC on the 8th. The estimated effect on the 8th ranges from −14% to +39%, within normal variation.
- **For most brands the effect lasts one day.** Averaged over the 7 days from the game, it drops to between +17% and +36% (excluding Genspark). Rippling, an HR software company, is the only one with a sign of a longer effect.
- **None of the 71 dates without a game produced an effect this large,** for any of the five brands. Since the smallest possible p with 71 placebos is 0.014, the Holm correction for five brands puts each individual p at 0.069. The strong evidence is the joint test (p = 0.014).

Every number comes from [`analysis/numbers.md`](analysis/numbers.md), generated by `analysis/run.py`.

## Methods

I follow chapters 8 and 9 of *Causal Inference in Python* (Matheus Facure). Each series is first divided by its mean over the 35 days before the game (Jan 4 to Feb 7), so every brand starts at 100%. The table above lists each step and where it lives in the code. The tests in `tests/` build simulated panels with a known effect and check that both estimators recover it, that the placebo test flags a large effect and stays quiet when there is none, and that difference-in-differences equals the coefficient of a regression with brand and date fixed effects (statsmodels). GitHub Actions runs them on every push.

## Limitations

- **Parallel trends cannot be tested.** In the 14 days before the game, 8 of 70 points fall outside the 90% placebo band (chance alone gives 7). That is consistent with the assumption but does not prove it. Since the series are in % of baseline, the assumption is proportional.
- **With one advertiser per group, there are no clustered standard errors or unit bootstrap.** The p-value is the rank of the real effect among 71 fake dates and has a floor of 0.014. Placebos across brands would allow at most 5 comparisons (smallest p of 0.2) and are used only as a check.
- **Spillover and anticipation** (Rippling released its ad on January 26) tend to bias the effect downward.
- **Brands were not drawn at random.** I chose first-timers with unambiguous names and rivals without ads. The results do not generalize to every advertiser.
- **Searches are not sales.** And Trends values are integers, sampled, with noise added by Google.
- **The joint test was defined after seeing the per-brand results.** A plain average of percentages would be dominated by Genspark, so each effect is standardized by the spread of that brand's own placebo effects.

## How to reproduce

Google Trends data may be used with the citation "Data source: Google Trends", but the terms do not allow automated collection. The exports are done by hand and are not in the repository. Open the four links in the Portuguese section above, download the "Interest over time" CSV from each, put the files in `data/raw/` (any file name), then run `pip install -r requirements.txt`, `pytest -q tests` and `python analysis/run.py`. Trends works on a sample of searches, so a new export may differ slightly from the one used here (exported on December 4, 2026).

---

Data source: Google Trends. Not affiliated with Google, the NFL or the brands mentioned.

I used Claude Code as a tool to write the code and review the text. I chose the topic and the question, directed the work and reviewed the results.
