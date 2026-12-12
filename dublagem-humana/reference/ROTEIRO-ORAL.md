# Escrever para o ouvido (PT-BR falado)

O texto é a maior parte da "humanidade". Uma voz neural lendo um texto de blog soa como blog.
Uma pessoa falando um texto vivo soa como pessoa — mesmo antes de qualquer filtro.

## As 8 regras

1. **Fale, não escreva.** Contraia: `pra`, `tá`, `cê` (só se for o tom do canal), `num`, `dá`.
   Conectivos de fala: `e`, `mas`, `então`, `só que`, `porque`, `aí`, `olha`.
2. **Uma ideia por linha.** A linha é um corte de câmera (1.5–3.5 s). Se a frase tem duas ideias,
   virou duas linhas.
3. **Comece com a pergunta ou a promessa.** 6–10 palavras. Nada de "Neste vídeo você vai aprender".
4. **Fale com uma pessoa:** `você`, presente, "o seu corpo", "a sua pele". Nunca "os indivíduos".
5. **Corte as palavras de papel:** `basicamente`, `na verdade`, `de certa forma`, `é importante destacar`,
   `podemos observar`. Se tirar e a frase continua igual, tire.
6. **Ritmo:** 3 frases curtas, 1 média, 1 curtíssima. O ouvido precisa de contraste.
7. **Número se fala:** "setenta por cento", "um em cada três", "metade". Nunca `70%` no `text`.
8. **Termine com loop:** a última linha responde e reabre ("e é por isso que..."), ou fecha com uma
   imagem forte. Sem "então é isso, pessoal".

## Antes → depois

**1. Abertura**
- Antes: "O objetivo deste vídeo é explicar o fenômeno do arrepio."
- Depois: "Por que a sua pele arrepia do nada?"

**2. Mecanismo**
- Antes: "O sistema nervoso simpático é responsável pela ativação dos músculos eretores."
- Depois: "O cerebro manda um alerta. | E ele viaja ate a pele."

**3. Número**
- Antes: "Aproximadamente 70% das pessoas relatam arrepios com música."
- Depois: "Sete em cada dez pessoas sentem arrepio com musica."

**4. Virada**
- Antes: "Contudo, em humanos, a piloereção possui função limitada."
- Depois: "Mas em nos, quase sem pelo... | isso nao esquenta quase nada."

**5. Fecho**
- Antes: "Portanto, conclui-se que o arrepio é um reflexo vestigial."
- Depois: "Entao o arrepio e um reflexo antigo. | O seu corpo nunca esqueceu como se proteger."

**6. Transição**
- Antes: "Dessa forma, podemos compreender que o processo continua."
- Depois: "Só que o corpo continua reagindo como se ainda tivesse uma pelagem grossa."

## Orçamento de palavras (para 68–72 s)

Com `speed: 0.87` (ritmo natural do edge-tts), a voz fala ~3.1 palavras por segundo **incluindo**
as pausas internas de pontuação, mas **sem** os gaps entre linhas (0.34 s), lead 0.3 e outro 1.0.

| duração | palavras | linhas (aprox.) |
|---|---|---|
| 30 s | ~75 | 8–10 |
| 45 s | ~115 | 12–14 |
| 60 s | ~155 | 15–18 |
| 70 s | **~180** | 18–20 |

Regra rápida: **~9–10 palavras por linha** em 18–20 linhas ≈ 70 s. O `dub.py` imprime quantas palavras
faltam ou sobram depois de gerar. Ajuste o texto, não o `speed` (o `speed` é a identidade da voz).

## Pontuação é direção

- `,` micro pausa (o `dub.py` alonga para ~0.13 s)
- `.` `?` `!` pausa de verdade (~0.21 s)
- `...` suspense (~0.34 s) — use 1 ou 2 por vídeo
- `—` interrupção (~0.17 s)
- `|` respiro de compasso (~0.30 s) — o diretor manual, fora da fala
- **CAIXA ALTA** não vira ênfase confiável no TTS: não use para gritar.

## Sem acentos (regra do canal)

`script.json`, `caps` e metadados em ASCII: `voce`, `nao`, `cerebro`, `musica`, `e`.
O edge-tts lê ASCII PT-BR bem. Cuidados:

- `e` (conjunção) vs `é` (verbo): em frase ambígua, reescreva ("o arrepio **eh** um reflexo" só se
  precisar; melhor trocar por "funciona como um reflexo").
- `esta` vs `está`: prefira "nesse momento", "agora".
- `porque` vs `por que` vs `porquê`: o TTS lê igual; nos `caps` isso importa para o leitor.
- Nome próprio/termo técnico: escreva fonético se a voz errar ("hipotalamo" costuma funcionar).

## Teste do ouvido (30 segundos)

Leia a linha em voz alta, na velocidade que você fala com um amigo. Se:
- faltar ar → quebre em duas linhas;
- soar "lido" → troque uma palavra escrita por uma falada;
- você não fizer uma pausa → não coloque `|`;
- você fizer uma pausa que o texto não marca → coloque `,` ou `|`.

## Estrutura que retém (70 s)

1. **0–3 s** gancho: pergunta ou imagem impossível (`gancho`)
2. **3–15 s** promessa + contexto: "pode ser X, Y ou Z" (`curioso`)
3. **15–45 s** mecanismo em 4–6 passos curtos (`explica`, alternando `curioso`)
4. **45–60 s** virada/dado que ninguém sabe (`revela` ou `perigo`)
5. **60–70 s** consequência + loop (`fecha`)

Se a virada não existir, o vídeo é enciclopédia. Toda curiosidade precisa de um "mas".
