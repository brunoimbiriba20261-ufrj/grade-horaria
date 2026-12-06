# 📅 Grade horária sem conflitos

**Computação 2 · Trabalho final**
Francisco Oliveira Navarro (DRE 126031478) · Bruno Imbiriba Campello Rocha (DRE 126051884)

## O problema

Todo período a faculdade precisa decidir **em que sala** e **em que horário** acontece cada aula.
Uma grade só serve se ninguém precisar estar em dois lugares ao mesmo tempo:

| Regra obrigatória | Exemplo de violação |
|---|---|
| Professor em dois lugares | Cabezas dando CAL2-A e CAL2-B na Seg 8h |
| Sala ocupada duas vezes | D107 com duas turmas na Ter 10h |
| Choque na grade do aluno | Elétrica 3º com Cálculo e Física no mesmo horário |
| Duas aulas da turma no mesmo dia | CAL2-A duas vezes na Quarta |
| Sala pequena demais | 55 alunos numa sala de 40 |
| Tipo de sala errado | Química Experimental fora do laboratório de química |
| Professor indisponível | Aula na sexta para quem avisou que não pode |

Há também uma **preferência**: não colocar turma pequena em sala com mais que o dobro de lugares.

No exemplo são 44 aulas, 7 salas e 20 horários: cerca de **10⁹⁴ grades possíveis**. Testar todas
é impossível, então usamos uma heurística.

## A solução

1. **Modelo (classes).** `Turma`, `Sala`, `Aula` e `Alocacao` guardam os dados. Um horário é uma
   tupla `(dia, faixa)`, por exemplo `("Seg", "8h")`, e uma grade é uma lista de `Alocacao`.
2. **Regras (herança e polimorfismo).** A classe mãe `Regra` tem o método `analisar(grade)`, que só
   levanta `NotImplementedError`. Cada uma das 8 filhas escreve o seu próprio `analisar`. As 4 regras
   de choque usam `contar_repetidos`, um método herdado da mãe.
3. **Custo.** `custo = 100 × violações obrigatórias + 1 × violações de preferência`.
4. **Simulated annealing** (`SimulatedAnnealing`). Começa com uma grade sorteada e muda uma aula por
   vez, de preferência uma que esteja em conflito. Às vezes aceita pioras, com chance
   `exp(−piora/temperatura)`, para não ficar preso. A temperatura cai a cada passo.
5. **Busca exata** (`BuscaExata`, backtracking). É um segundo otimizador, filho da mesma classe
   `Otimizador`, com o mesmo método `resolver()`. Serve para provar se existe ou não grade válida.

## Como garantimos que a resposta está certa

| Verificação | Onde |
|---|---|
| **Fiscal independente**: compara as aulas duas a duas, sem usar as classes de regra | `grade.py → verificar_grade` |
| **Checagem de viabilidade**: condições necessárias que, se falharem, provam que é impossível (e dizem por quê) | `grade.py → checar_viabilidade` |
| **Busca exata**: se termina sem achar grade, está provado que não existe | `grade.py → BuscaExata` |
| **16 testes automáticos**: cada regra num caso feito à mão; regras × fiscal em 1000 grades sorteadas; annealing × busca exata em 30 instâncias; casos impossíveis; planilhas com erro | `test_grade.py` |

Tudo isso também aparece no app, na aba **✅ Prova de que está certa**.

## Como rodar

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt

streamlit run app.py               # abre o app no navegador
pytest -q                          # roda os testes (16 passam, ~35 s)
```

### Publicar na internet (Streamlit Community Cloud, grátis)

1. Suba esta pasta para um repositório no GitHub.
2. Acesse <https://share.streamlit.io>, faça login com o GitHub e clique em **Create app**.
3. Escolha o repositório, a branch `main` e o arquivo `app.py`. Clique em **Deploy**.

## O que tem no app

| Aba | O que mostra |
|---|---|
| 🧩 O problema | Explicação para leigos, a tabela de regras e o esquema das classes |
| 📋 Dados | Tabelas editáveis (turmas, salas, indisponibilidades) e gráficos de capacidade e de carga por professor |
| 🗓️ Grade gerada | Tabela dia × horário filtrada por curso, professor ou sala (conflitos em vermelho); mapa de ocupação das salas; download em CSV |
| ✅ Prova | As verificações acima, rodando ao vivo |
| 🔥 Como o algoritmo pensa | Curvas de custo e de temperatura e uma barra deslizante para ver a grade se arrumando |
| 🖐️ Mexa você mesmo | Mova uma aula à mão e veja o fiscal apontar o conflito na hora |

Também é possível sortear dados aleatórios ou carregar suas próprias planilhas CSV pela barra lateral
(modelos em `exemplos/`).

## Organização

```
grade_horaria_simples/
├── grade.py            tudo o que não é tela, em 6 partes:
│                         1. modelo: Turma, Sala, Aula, Alocacao
│                         2. regras: Regra e as 8 filhas
│                         3. Problema e Avaliacao
│                         4. Otimizador, SimulatedAnnealing e BuscaExata
│                         5. verificar_grade e checar_viabilidade
│                         6. leitura das planilhas, exemplo e dados aleatórios
├── app.py              a tela (Streamlit + Plotly Express)
├── test_grade.py       testes automáticos (pytest)
├── exemplos/           turmas.csv, salas.csv, indisponibilidades.csv
└── requirements.txt
```

## O que mudou em relação à primeira versão

- `ConflitoEstudante` proibia **quaisquer** duas aulas no mesmo horário, como se todos os alunos
  fossem a mesma pessoa. Agora cada turma pertence a um **grupo** (curso e período) e só turmas do
  mesmo grupo não podem coincidir. Isso permite usar várias salas ao mesmo tempo.
- As turmas podem ter **várias aulas por semana**, em dias diferentes.
- Novas regras: tipo de sala (laboratórios) e indisponibilidade de professor.
- Foram adicionadas a checagem de viabilidade, a busca exata e os testes automáticos.
- O código foi reescrito só com o que vimos em aula: classes com `__init__`, herança, `super()`,
  listas, dicionários, tuplas, `for`/`if` e `try`/`except`. Tudo ficou em dois arquivos
  (`grade.py` e `app.py`), e a grade é mostrada como tabela pandas em vez de HTML.
