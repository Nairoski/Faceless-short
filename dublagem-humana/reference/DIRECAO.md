# Direção de voz (dir)

Cada linha do `script.json` recebe **uma** direção. A direção muda três coisas no edge-tts:
velocidade (rate), altura (pitch em semitons, relativo à voz) e volume. O `dub.py` ainda aplica uma
variação minúscula por linha (±1% de rate, ±0.1 st) para duas linhas seguidas nunca saírem idênticas.

| dir | rate | pitch | vol | sensação | quando usar |
|---|---|---|---|---|---|
| `gancho` | +7% | +1.3 st | +8% | inclina para frente, "presta atenção" | 1ª linha, pergunta de abertura, promessa |
| `curioso` | +3% | +0.7 st | +3% | olho brilhando, descoberta | contexto, "pode ser X ou Y", curiosidade |
| `explica` | 0 | 0 | 0 | chão firme, claro | mecanismo, passo a passo, frase neutra |
| `revela` | −7% | +0.5 st | +6% | peso, "aqui está o segredo" | o dado surpreendente, a virada, o nome |
| `perigo` | −3% | −1.1 st | +9% | grave, alerta | risco, aviso, "cuidado", tensão |
| `brinca` | +9% | +1.6 st | +6% | leve, sorrindo | ironia, comparação engraçada, alívio |
| `calor` | −2% | +0.4 st | +3% | próximo, empático | "em você", saúde, algo humano |
| `fecha` | −6% | −0.3 st | +3% | pouso, "é isso" | última linha, loop, frase final |

Atalhos em inglês: `hook` `curious` `explain` `reveal` `danger` `play` `warm` `close`.

## Como escolher (regra prática)

1. **1ª linha** = `gancho` se for pergunta; `curioso` se for dado; `perigo` se for ameaça.
2. **Corpo** alterna `explica` com `curioso`/`calor`. Nunca 3 `explica` seguidos.
3. **A virada** (o número, o nome, o "mas") = `revela`. Se a virada for ruim/assustadora, `perigo`.
4. **Alívio cômico** = `brinca`, no máximo 1 por vídeo.
5. **Última linha** = `fecha`. Se a penúltima já fecha, a última pode ser `revela` + `fecha`.

## `auto` (quando você não quer decidir)

`"dir": "auto"` aplica:
- 1ª linha com `?` → `gancho`
- última → `fecha`
- linha com `nao/nunca/cuidado/perigo/morte/pior` → `perigo`
- linha com ≤ 6 palavras → `revela`
- resto → `explica`

Funciona, mas o resultado é genérico. Em vídeo importante, escreva o `dir` à mão.

## O `|` (respiro de compasso)

`"Pode ser frio, | medo, | ou uma musica que te emociona."`

O `|` alonga a pausa mais próxima para ~0.30 s (ou insere 0.15 s se não houver pausa). Use para:
- separar os itens de uma lista emocional ("frio | medo | aquela musica");
- criar suspense antes da palavra que revela ("e o nome disso é... | pele de galinha");
- dar espaço para a cena respirar.

**Máximo 2 por linha**, senão vira câmera lenta. O `|` não entra no `text` falado, no `caps` nem no `words.json`.

## Respiração

Por padrão o `dub.py` inspira antes de uma linha quando o vão anterior é ≥ 0.34 s (a partir da 2ª linha).
É uma inspiração sintetizada, macia, ~−30 dB abaixo da voz. Para uma linha curta ou colada, `"breath": false`.
Para forçar (ex.: antes de uma confissão), `"breath": true`.

## Exemplo completo

```json
{
  "voice": "pt-BR-FranciscaNeural",
  "speed": 0.87,
  "lead": 0.3, "outro": 1.0, "gap": 0.34,
  "lines": [
    { "text": "Por que a sua pele arrepia do nada?", "dir": "gancho" },
    { "text": "Pode ser frio, | medo, | ou uma musica que te emociona.", "dir": "curioso" },
    { "text": "Quando isso acontece, o cerebro manda um alerta.", "dir": "explica" },
    { "text": "Esse alerta viaja pelo sistema nervoso ate a pele.", "dir": "explica" },
    { "text": "Na base de cada pelo existe um musculo minusculo.", "dir": "curioso" },
    { "text": "Ele se chama musculo eretor do pelo.", "dir": "revela" },
    { "text": "Quando o alerta chega, ele se contrai e puxa o pelo pra cima.", "dir": "explica" },
    { "text": "A pele ao redor sobe e forma... | a pele de galinha.", "dir": "revela" },
    { "text": "Em animais peludos, isso prende ar quente ou faz o corpo parecer maior.", "dir": "curioso" },
    { "text": "E uma resposta antiga: medo ou frio pedem mais protecao.", "dir": "calor" },
    { "text": "Mas em nos, quase sem pelo, isso nao esquenta muito.", "dir": "revela" },
    { "text": "So que o corpo continua reagindo como se ainda tivesse uma pelagem grossa.", "dir": "explica" },
    { "text": "Por isso a pele de galinha aparece quando voce sente frio...", "dir": "curioso" },
    { "text": "...ou quando uma musica te pega de surpresa.", "dir": "revela" },
    { "text": "Entao o arrepio e um reflexo antigo do nosso corpo.", "dir": "fecha" },
    { "text": "E um lembrete de que o seu corpo nunca esqueceu como se proteger.", "dir": "fecha" }
  ]
}
```

## Erros de direção que matam a naturalidade

- **Tudo `gancho`**: parece propaganda de TV. Gancho é só a abertura.
- **Tudo `explica`**: plano, sem vale e sem pico. O ouvido desliga.
- **`revela` em toda linha**: nada é surpresa. Guarde para 2–3 momentos.
- **`brinca` no assunto errado**: em tema de saúde/medo, quebra a confiança.
- **`perigo` sem motivo**: o público sente o exagero e sai.
- **Suspirar antes de cada linha** (breath em tudo): vira novela. Deixe o automático trabalhar.
