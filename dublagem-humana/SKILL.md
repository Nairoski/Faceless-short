---
name: dublagem-humana
description: Deixa a dublagem dos shorts do Ponto Cego humana, animada e natural. Use SEMPRE que for criar, refazer ou melhorar a voz/narração de um short: dublagem, locução, narração, TTS, "voz robótica", "voz mais natural", "mais humana", "mais animada", trocar a voz, ajustar ritmo/emoção, casting de voz, ou antes de renderizar/publicar qualquer vídeo faceless em PT-BR. Substitui voice.py + words.py do pipeline faceless-shorts por edge-tts neural PT-BR com direção de emoção por linha, respirações e humanização, entregando data/narration.wav, lines.json e words.json prontos para o capture.mjs/mix.py.
---

# Dublagem humana (Ponto Cego)

A voz robótica não se conserta só com filtro. Ela é **70% texto falado, 20% direção, 10% pós-produção**.
Esta skill ataca as três camadas e entrega os mesmos arquivos do pipeline, então o resto (cenas, `check`,
`cues`, `mix.py`, render) não muda.

```
script.json  ->  dub.py  ->  data/narration.wav + lines.json + words.json + voice.json
                                  |
                                  +-> qa.py (números) + escuta (ouvido) -> check/cues/mix
```

## Regra de ouro

**Se o texto não parece alguém falando, nenhuma voz salva.** Antes de gerar, leia em voz alta.
Se soar como legenda ou post de blog, reescreva. `reference/ROTEIRO-ORAL.md` tem as regras e exemplos.

## Quando usar

- Todo short novo do Ponto Cego (PT-BR), antes do `capture.mjs check`.
- Refazer a voz de um vídeo existente sem refazer as cenas (os tempos saem exatos no `words.json`).
- Trocar voz, ritmo ou emoção de uma linha específica.
- Quando o dono disser que a narração está "robótica", "sem graça", "lenta", "apressada" ou "sem emoção".

## 0. Setup (uma vez)

```powershell
& "C:\Users\Nairoski\.faceless-shorts\venv\Scripts\python.exe" -m pip install edge-tts
& "C:\Users\Nairoski\.faceless-shorts\venv\Scripts\python.exe" SKILL\scripts\dub.py --voices
```

`SKILL` = `C:\Users\Nairoski\.claude\skills\dublagem-humana`.
Precisa de internet na geração (voz neural do Edge). Depois de gerado, o áudio é local.
`ffmpeg` já está em `C:\Users\Nairoski\.faceless-shorts\bin`.

## 1. Casting (quando a voz ainda não foi escolhida)

```powershell
& "C:\Users\Nairoski\.faceless-shorts\venv\Scripts\python.exe" SKILL\scripts\dub.py --preview --open
```

Gera a mesma frase nas 3 vozes PT-BR × 4 direções, mais a Maria (SAPI) para comparar, numa página
com player. **Escute de fone** e escolha. Padrão do canal: `pt-BR-FranciscaNeural` (feminina, calorosa),
que é a evolução natural da Maria. `pt-BR-AntonioNeural` para tom documental/grave;
`pt-BR-ThalitaMultilingualNeural` para um tom mais jovem.

## 2. Escrever para o ouvido + dar direção

No `script.json`, cada linha é um **corte** (1.5–3 s). Adicione `dir` em cada linha:

```json
{
  "voice": "pt-BR-FranciscaNeural",
  "speed": 0.87,
  "lead": 0.3, "outro": 1.0, "gap": 0.34,
  "lines": [
    { "text": "Por que a sua pele arrepia do nada?", "dir": "gancho" },
    { "text": "Pode ser frio, | medo, | ou uma musica que te emociona.", "dir": "curioso" },
    { "text": "Mas em nos, quase sem pelo, isso nao esquenta muito.", "dir": "revela" },
    { "text": "Entao o arrepio e um reflexo antigo do nosso corpo.", "dir": "fecha" }
  ]
}
```

- `dir`: `gancho · curioso · explica · revela · perigo · brinca · calor · fecha`
  (também aceita `auto`). Tabela completa e quando usar: `reference/DIRECAO.md`.
- `|`: respiro de compasso. Use **no máximo 2 por linha** e só em viradas: depois do setup,
  antes da palavra que revela. Sem `|`, a pontuação normal já cria as pausas.
- `speed`: **0.85–0.92** é o ponto natural. `1.0` soa apressado. 180 palavras ≈ 70 s a 0.87.
- `breath: false` numa linha curta tira a respiração automática; `true` força.
- `pauses: false` no topo desliga o alongamento de pausas (só para depurar).

**Não reescreva a linha trocando o sentido para caber no tempo** — corte palavras, não conteúdo.
`reference/ROTEIRO-ORAL.md` tem o orçamento de palavras e 5 exemplos antes/depois.

## 3. Gerar

```powershell
$env:PATH="C:\Users\Nairoski\.faceless-shorts\bin;$env:PATH"
& "C:\Users\Nairoski\.faceless-shorts\venv\Scripts\python.exe" SKILL\scripts\dub.py "C:\Users\Nairoski\faceless-shorts\<short>"
```

Saída:
- `data/narration.wav` — 48 kHz mono, com respirações, pausas musicais, EQ, compressão e ambiente.
- `data/lines.json` — **os mesmos tempos exatos** que o `capture.mjs` usa.
- `data/words.json` / `words.txt` — timing exato por palavra (não passa pelo Whisper).
- `data/voice.json` — o que foi feito em cada linha (dir, rate, pitch), para reproduzir.
- `data/tts_cache/` — cache por linha; mudar uma linha não re-sintetiza as outras.
- `data/narration.prev.wav` — backup da narração anterior.

**Nunca rode `words.py` depois do `dub.py`.** Ele re-alinha com Whisper `small.en` e estraga o PT-BR.
O `dub.py` substitui `voice.py` **e** `words.py`.

## 4. QA: números + ouvido

```powershell
& "...\python.exe" SKILL\scripts\qa.py "C:\Users\Nairoski\faceless-shorts\<short>" --compare "caminho\voz-antiga.wav"
```

O `qa.py` mede o que o ouvido sente: ritmo (ppm), variação de tom (st), pausas, dinâmica, pico,
LUFS e clipping. Alvos: duração 66–74 s (canal 68–72), 125–200 ppm, variação de tom ≥ 1.8 st,
pausa média 0.20–0.55 s, pico −3..−1 dBFS, ~−16 LUFS.

Depois **escute a narração inteira** (não só a folha de QA) e responda:
- [ ] Dá para ouvir a emoção mudar entre as linhas (gancho → explica → revela)?
- [ ] As respirações soam naturais e não em cima da palavra?
- [ ] Nenhuma pausa longa demais (≥ 1.1 s) nem atropelo de palavras?
- [ ] Nenhum "estalo"/corte seco no começo/fim de linha?
- [ ] Soa como uma pessoa explicando, não como leitor de notícias?

Se falhar, use a tabela de sintomas abaixo. Corrija e regenere **só a linha** (o cache cuida do resto).

## 5. Integrar no pipeline Inside Out

A ordem vira:

```powershell
& "...\python.exe" SKILL\scripts\dub.py <projeto>       # voz + lines + words
node tools/capture.mjs check                            # CHECK OK
node tools/capture.mjs cues
& "...\python.exe" tools/mix.py
node tools/capture.mjs sheet review/all.jpg 0.5 9
node tools/capture.mjs video renders/<nome>-raw.mp4
# overlay do selo + publicar como sempre
```

O `mix.py` normaliza a voz para −19 dB RMS e ducka a música; a humanização sobrevive.
Se o `check` reclamar de palavra faltando, o `script.json` mudou depois da geração: rode o `dub.py` de novo
(não edite o `words.json` à mão).

## 6. Sintomas e correções

| sintoma | causa provável | correção |
|---|---|---|
| robótica, plana | texto escrito + `dir` igual em tudo | reescreva com `ROTEIRO-ORAL.md`; alterne `dir`; aumente `revela`/`gancho` |
| apressada, atropela | `speed` 1.0 / muitas palavras por linha | `speed` 0.87; quebre a linha em duas (cada uma é um corte) |
| lenta, arrastada | pausas demais / `gap` alto | `gap` 0.28–0.34; corte `|`; `speed` 0.90 |
| sem emoção na virada | linha `explica` no momento do dado | `revela` (mais lenta, mais grave) ou `perigo` |
| respiração estranha | respiração antes de linha curta | `breath: false` na linha; ou aumente `gap` para ≥ 0.38 |
| pausa longa demais | `|` em excesso ou `gap` grande | remova `|`; `gap` ≤ 0.36 |
| voz errada | `voice` antigo (`pt-BR-Maria`) | `dub.py` mapeia para Francisca; confira `data/voice.json` |
| duração fora de 68–72 | texto curto/longo | o `dub.py` imprime quantas palavras faltam/sobram |
| edge-tts offline | sem internet / 429 | tente de novo (o script já repete); se persistir, avise o dono |
| acento sumiu/`?` | arquivo salvo em ANSI | `script.json` sempre UTF-8; no Windows evite `Set-Content` sem `-Encoding UTF8` |

## 7. Identidade de voz do Ponto Cego

- Uma voz só no canal (consistência = marca). Não troque de voz entre vídeos sem o dono pedir.
- Feminina, calorosa, curiosa; nunca locutor de jornal, nunca infantil.
- O gancho pode ser 5–8% mais rápido e 1 st acima; o fecho, 6% mais lento.
- A voz não substitui a cena: o corte de imagem tem que cair no início da linha.
- Regra do canal: texto em ASCII (sem acentos) em `script.json`, caps e metadados. O edge-tts lê
  ASCII PT-BR corretamente; se uma palavra ficar ambígua (`e` = "e" ou "é"), reescreva a frase.

## Nunca

- Publicar com QA pendente ou `CHECK OK` ausente.
- Rodar `words.py` depois do `dub.py`.
- Trocar a voz do canal sem pedido do dono.
- Usar voz paga/API com chave (o edge-tts é gratuito e sem conta).
- Copiar narração de outro criador; a direção é sua, o texto é original.
