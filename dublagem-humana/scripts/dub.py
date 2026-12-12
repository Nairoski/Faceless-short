"""Dublagem humana para os shorts do Ponto Cego.

edge-tts (voz neural PT-BR) + direcao de emocao por linha + respiracao + pausas
musicais + humanizacao do audio. Entrega os mesmos arquivos do pipeline:

  data/narration.wav   voz final, 48 kHz mono, humanizada
  data/lines.json      { duration, voice, speed, lines:[{i,text,start,end,dur}] }
  data/words.json      [{ w, line, s, e }]  (timing exato, sem Whisper)
  data/voice.json      metadata (dir/rate/pitch de cada linha)

Uso:
  python dub.py <projeto>                 gera a dublagem
  python dub.py <projeto> --no-humanize   voz crua (debug)
  python dub.py <projeto> --preview       casting: mesma frase em 3 vozes x 4 direcoes
  python dub.py --voices                  lista as vozes
  python dub.py --dirs                    lista as direcoes

NAO rode words.py depois deste script: o words.json daqui e exato.
"""
import argparse, asyncio, bisect, hashlib, json, os, re, shutil, subprocess, sys
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.io import wavfile

SR_TTS = 24000
SR = 48000
HOME = Path(os.environ.get('FACELESS_HOME', Path.home() / '.faceless-shorts'))
SKILL = Path(__file__).resolve().parent.parent

VOICES = {
    'pt-BR-FranciscaNeural': ('Feminina, calorosa e clara (padrao Ponto Cego)', 205.0),
    'pt-BR-AntonioNeural': ('Masculina, grave e confiavel', 112.0),
    'pt-BR-ThalitaMultilingualNeural': ('Feminina, jovem e expressiva', 214.0),
}
VOICE_ALIASES = {
    'pt-br-maria': 'pt-BR-FranciscaNeural', 'maria': 'pt-BR-FranciscaNeural',
    'microsoft maria desktop': 'pt-BR-FranciscaNeural', 'maria desktop': 'pt-BR-FranciscaNeural',
    'francisca': 'pt-BR-FranciscaNeural', 'pt-br-francisca': 'pt-BR-FranciscaNeural',
    'antonio': 'pt-BR-AntonioNeural', 'pt-br-antonio': 'pt-BR-AntonioNeural',
    'daniel': 'pt-BR-AntonioNeural', 'thalita': 'pt-BR-ThalitaMultilingualNeural',
}
# dir: (rate %, semitons, volume %)
DIRS = {
    'gancho':  (7,  1.3,  8),   # abertura / pergunta que prende
    'curioso': (3,  0.7,  3),   # explicando com interesse
    'explica': (0,  0.0,  0),   # neutro, claro
    'revela':  (-7, 0.5,  6),   # a virada, o dado surpreendente
    'perigo':  (-3, -1.1, 9),   # alerta, tensao
    'brinca':  (9,  1.6,  6),   # leve, divertido
    'calor':   (-2, 0.4,  3),   # empatico, proximo
    'fecha':   (-6, -0.3, 3),   # ultima linha, pouso
}
DIR_ALIASES = {
    'hook': 'gancho', 'curious': 'curioso', 'explain': 'explica', 'reveal': 'revela',
    'danger': 'perigo', 'play': 'brinca', 'warm': 'calor', 'close': 'fecha',
    'normal': 'explica', 'neutro': 'explica', 'tensao': 'perigo', 'alerta': 'perigo',
    'abertura': 'gancho', 'final': 'fecha', 'fechamento': 'fecha', 'joke': 'brinca',
}


# ---------------------------------------------------------------- utilidades
def log(*a):
    print(*a, flush=True)


def require_edge():
    try:
        import edge_tts  # noqa: F401
    except ImportError:
        raise SystemExit('edge-tts nao instalado. Rode:\n  '
                         + sys.executable + ' -m pip install edge-tts')


def ffmpeg_bin(name='ffmpeg'):
    p = shutil.which(name)
    if p:
        return p
    for c in (HOME / 'bin' / f'{name}.exe', HOME / 'bin' / name):
        if c.exists():
            return str(c)
    raise SystemExit(f'{name} nao encontrado no PATH. Adicione {HOME / "bin"} ao PATH.')


def db(x):
    return 10 ** (x / 20)


def lp(x, f, o=2):
    b, a = signal.butter(o, min(f, SR / 2 - 200) / (SR / 2), 'low')
    return signal.lfilter(b, a, x)


def hp(x, f, o=2):
    b, a = signal.butter(o, max(f, 20) / (SR / 2), 'high')
    return signal.lfilter(b, a, x)


def bp(x, f0, f1, o=2):
    b, a = signal.butter(o, [max(f0, 30) / (SR / 2), min(f1, SR / 2 - 200) / (SR / 2)], 'band')
    return signal.lfilter(b, a, x)


def norm_word(w):
    return re.sub(r'[^a-z0-9]+', '', w.lower())


def clean_text(t):
    return re.sub(r'\s+', ' ', str(t).replace('|', ' ')).strip()


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-') or 'voz'


# ---------------------------------------------------------------- TTS
async def synth(sem, voice, text, rate, pitch, vol):
    import edge_tts
    async with sem:
        last = None
        for attempt in range(4):
            try:
                c = edge_tts.Communicate(text, voice, rate=f'{rate:+d}%', pitch=f'{pitch:+d}Hz',
                                         volume=f'{vol:+d}%', boundary='WordBoundary')
                mp3, words = bytearray(), []
                async for ch in c.stream():
                    if ch['type'] == 'audio':
                        mp3 += ch['data']
                    elif ch['type'] == 'WordBoundary':
                        words.append({'w': ch['text'], 's': ch['offset'] / 1e7, 'd': ch['duration'] / 1e7})
                if len(mp3) < 400:
                    raise RuntimeError('audio vazio')
                return bytes(mp3), words
            except Exception as e:                       # rede, 429, timeout...
                last = e
                if attempt < 3:
                    await asyncio.sleep(1.2 * (attempt + 1))
        raise RuntimeError(f'edge-tts falhou em "{text[:40]}": {last}')


def decode(mp3):
    r = subprocess.run([ffmpeg_bin(), '-v', 'error', '-i', 'pipe:0', '-f', 'f32le',
                        '-ac', '1', '-ar', str(SR_TTS), '-'], input=mp3, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError('ffmpeg nao decodificou o audio do edge-tts: ' + r.stderr.decode('utf-8', 'replace')[:300])
    return np.frombuffer(r.stdout, dtype=np.float32).astype(np.float64)


def trim(x):
    """tira o silencio da borda e devolve tambem o offset removido (s)"""
    if not len(x):
        return x, 0.0
    thr = max(0.006, np.abs(x).max() * 0.012)
    idx = np.where(np.abs(x) > thr)[0]
    if not len(idx):
        return x, 0.0
    a = max(0, idx[0] - int(0.008 * SR_TTS))
    b = min(len(x), idx[-1] + int(0.045 * SR_TTS))
    return x[a:b], a / SR_TTS


def silences(x, min_len=0.055, thr=0.010):
    hop = int(0.01 * SR_TTS)
    n = len(x) // hop
    if n < 2:
        return []
    rms = np.sqrt(np.mean(x[:n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    quiet = rms < max(thr, np.abs(x).max() * 0.012)
    out, st = [], None
    for f, q in enumerate(quiet):
        if q and st is None:
            st = f
        if (not q or f == n - 1) and st is not None:
            s, e = st * 0.01, f * 0.01
            if e - s >= min_len and s > 0.03 and e < len(x) / SR_TTS - 0.05:
                out.append((s, e))
            st = None
    return out


def pause_targets(pauses, words, tokens=()):
    """quanto cada pausa interna deveria durar, olhando a pontuacao da palavra anterior no SCRIPT"""
    starts = [w['s'] for w in words]
    tg = []
    for s, e in pauses:
        j = bisect.bisect_left(starts, s - 0.02) - 1
        tok = '' if j < 0 else (tokens[j] if j < len(tokens) else words[j]['w']).strip()
        cur = e - s
        if tok.endswith('...') or tok.endswith('\u2026'):
            t = 0.34
        elif re.search(r'[.!?]$', tok):
            t = 0.21
        elif re.search(r'[,;:]$', tok):
            t = 0.13
        elif tok.endswith('-') or tok.endswith('\u2014'):
            t = 0.17
        else:
            t = cur
        tg.append(max(cur, t))
    return tg


def warp(x, pauses, targets, beats=()):
    """remove cada pausa e reinsere no tamanho alvo; 'beats' = pontos onde entra um respiro de compasso"""
    cuts = [[s, e, max(0.0, tgt - (e - s))] for (s, e), tgt in zip(pauses, targets)]
    for t in beats:                                    # | = respiro de compasso, se nao houver pausa perto
        if any(abs(t - (c[0] + c[1]) / 2) < 0.22 for c in cuts):
            continue
        cuts.append([t, t, 0.15])
    cuts.sort(key=lambda c: c[0])
    out, cur, shift = [], 0.0, 0.0
    marks, fade_in = [], False
    for s, e, extra in cuts:
        i0, i1 = int(round(s * SR_TTS)), int(round(e * SR_TTS))
        if i0 < int(round(cur * SR_TTS)):
            continue
        seg = x[int(round(cur * SR_TTS)):i0]
        if extra > 0 and len(seg):
            k = min(len(seg), int(0.008 * SR_TTS), max(1, len(seg) // 4))
            seg = seg.copy()
            seg[-k:] *= np.linspace(1, 0, k)
            fade_in = True
        if fade_in and len(seg):
            k = min(len(seg), int(0.008 * SR_TTS), max(1, len(seg) // 4))
            seg = seg.copy()
            seg[:k] *= np.linspace(0, 1, k)
            fade_in = False
        out.append(seg)
        out.append(np.zeros(int(round(extra * SR_TTS))))
        shift += extra
        marks.append((e, shift))
        cur = e
    out.append(x[int(round(cur * SR_TTS)):])
    return np.concatenate(out) if out else x, marks


def map_times(times, marks):
    if not marks:
        return list(times)
    ends = [m[0] for m in marks]
    out = []
    for t in times:
        k = bisect.bisect_right(ends, t)
        out.append(t + (marks[k - 1][1] if k else 0.0))
    return out


def breath(dur, level, seed):
    rng = np.random.default_rng(seed)
    n = max(8, int(dur * SR_TTS))
    t = np.arange(n) / SR_TTS
    nz = rng.standard_normal(n)
    body = bp(nz, 380, 1900, 2)
    air = lp(nz, 260, 2) * 0.5
    e = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.35
    e *= 0.65 + 0.35 * np.exp(-((t / dur - 0.38) / 0.22) ** 2)
    b = (body * 0.9 + air) * e
    b /= (np.abs(b).max() + 1e-9)
    return b * level


# ---------------------------------------------------------------- humanizacao
def compressor(x, thr_db=-24.0, ratio=2.6, smooth_ms=14.0):
    hop = max(1, int(0.008 * SR))
    k = np.ones(hop) / hop
    env = np.sqrt(np.convolve(x * x, k, 'same') + 1e-12)
    thr = db(thr_db)
    g = np.ones_like(env)
    m = env > thr
    g[m] = (thr / env[m]) ** (1 - 1 / ratio)
    a = np.exp(-1 / (SR * smooth_ms / 1000))
    g = signal.lfilter([1 - a], [1, -a], g)
    y = x * g
    r0 = np.sqrt(np.mean(x * x) + 1e-12)
    r1 = np.sqrt(np.mean(y * y) + 1e-12)
    return y * (r0 / r1) ** 0.75


def reverb(x, seconds=0.22, wet=0.085, seed=3):
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    t = np.arange(n) / SR
    ir = rng.standard_normal(n) * np.exp(-t / 0.055)
    ir = lp(ir, 4200)
    ir[0] = 0
    ir /= np.sqrt(np.sum(ir * ir) + 1e-12)
    tail = signal.fftconvolve(x, ir)[:len(x)]
    return x + tail * wet


def room_tone(n, level=-60.0, seed=7):
    rng = np.random.default_rng(seed)
    w = rng.standard_normal(n)
    f = np.fft.rfftfreq(n, 1 / SR)
    f[0] = f[1]
    s = np.fft.rfft(w) / np.sqrt(f)
    x = np.fft.irfft(s, n)
    x -= x.mean()
    return x / (np.abs(x).max() + 1e-9) * db(level)


def humanize(x):
    y = hp(x, 82)
    y = y + 0.16 * lp(y, 190)                       # calor
    y = y + 0.10 * bp(y, 2100, 4300)                # presenca
    y = y - 0.11 * hp(y, 8200)                      # doma o sibilo
    y = compressor(y, -23.5, 2.5, 15)
    y = np.tanh(y * 1.10) / 1.10                    # saturacao suave
    y = reverb(y)
    y = lp(y, 15500)
    y = y + room_tone(len(y))
    y *= db(-1.2) / (np.abs(y).max() + 1e-9)
    return y


# ---------------------------------------------------------------- alinhamento palavra a palavra
def align(script_words, heard, t0, t1):
    from difflib import SequenceMatcher
    a = [norm_word(w) for w in script_words]
    b = [norm_word(h[0]) for h in heard]
    times = [None] * len(a)
    for blk in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            if blk.a + k < len(a) and blk.b + k < len(b):
                times[blk.a + k] = (heard[blk.b + k][1], heard[blk.b + k][2])
    i = 0
    while i < len(a):
        if times[i] is not None:
            i += 1
            continue
        j = i
        while j < len(a) and times[j] is None:
            j += 1
        lo = times[i - 1][1] if i > 0 else t0
        hi = times[j][0] if j < len(a) else t1
        if hi <= lo:
            hi = lo + 0.05 * (j - i)
        L = [max(1, len(a[k])) for k in range(i, j)]
        tot = sum(L) or 1
        c = lo
        for k, l in zip(range(i, j), L):
            d = (hi - lo) * l / tot
            times[k] = (c, c + d * 0.9)
            c += d
        i = j
    return times


# ---------------------------------------------------------------- geracao
def voice_id(name):
    if not name:
        return 'pt-BR-FranciscaNeural'
    raw = str(name).strip()
    if raw in VOICES:
        return raw
    key = re.sub(r'\s+', ' ', raw.lower()).replace('_', '-')
    if key in VOICE_ALIASES:
        return VOICE_ALIASES[key]
    if key.startswith('pt-br-'):
        for v in VOICES:
            if v.lower() == key:
                return v
    log(f'[aviso] voz "{raw}" nao mapeada; usando pt-BR-FranciscaNeural')
    return 'pt-BR-FranciscaNeural'


def line_dir(ln, i, n, raw):
    d = str(ln.get('dir') or raw.get('dir') or 'explica').strip().lower()
    if d == 'auto':
        t = clean_text(ln['text'])
        if i == 0 and '?' in t:
            d = 'gancho'
        elif i == n - 1:
            d = 'fecha'
        elif re.search(r'\b(nao|nunca|cuidado|perigo|morte|pior)\b', t, re.I):
            d = 'perigo'
        elif len(t.split()) <= 6:
            d = 'revela'
        else:
            d = 'explica'
    return DIR_ALIASES.get(d, d if d in DIRS else 'explica')


def cache_path(proj, key):
    d = proj / 'data' / 'tts_cache'
    d.mkdir(parents=True, exist_ok=True)
    return d / f'{key}.npz'


def load_cached(proj, key):
    p = cache_path(proj, key)
    if not p.exists():
        return None
    try:
        z = np.load(p, allow_pickle=True)
        return z['x'].astype(np.float64), json.loads(str(z['words']))
    except Exception:
        return None


def save_cached(proj, key, x, words):
    np.savez_compressed(cache_path(proj, key), x=x.astype(np.float32), words=json.dumps(words))


def generate(proj, args):
    require_edge()
    S = json.loads((proj / 'script.json').read_text(encoding='utf-8-sig'))
    voice = voice_id(args.voice or S.get('voice'))
    base = VOICES[voice][1]
    s_speed = S.get('speed')
    if args.speed is not None:
        speed = float(args.speed)
    elif s_speed is None or abs(float(s_speed) - 1.0) < 1e-6:
        speed = 0.87                       # ritmo natural; 1.0 do SAPI soa apressado no edge-tts
    else:
        speed = float(s_speed)
    lead = float(S.get('lead', 0.32))
    outro = float(S.get('outro', 1.0))
    gap0 = float(S.get('gap', 0.34))
    lines = S.get('lines') or []
    if not lines:
        raise SystemExit('script.json sem "lines"')
    speed_rate = round((speed - 1.0) * 100)

    jobs, meta = [], []
    for i, ln in enumerate(lines):
        text = clean_text(ln['text'])
        if not text:
            raise SystemExit(f'linha {i} sem texto')
        d = line_dir(ln, i, len(lines), S)
        rate, semis, vol = DIRS[d]
        rng = np.random.default_rng(1000 + i * 37 + sum(map(ord, text)) % 97)
        rate += speed_rate + round(rng.uniform(-1.2, 1.2))
        semis += rng.uniform(-0.10, 0.10)
        vol += round(rng.uniform(-1.2, 1.2))
        pitch = int(round(base * (2 ** (semis / 12) - 1)))
        pitch = max(-45, min(45, pitch))
        jobs.append((voice, text, rate, pitch, vol))
        meta.append({'i': i, 'text': text, 'dir': d, 'rate': rate, 'pitch': pitch, 'vol': vol})

    log(f'voz: {voice}  x{speed}  ({len(jobs)} linhas)')
    if args.speed is None and (s_speed is None or abs(float(s_speed) - 1.0) < 1e-6):
        log('[ritmo] speed 1.0 (ou ausente) -> 0.87: e o ponto natural do edge-tts em PT-BR')

    cached, missing = {}, []
    for idx, j in enumerate(jobs):
        key = hashlib.md5(repr(j).encode('utf-8')).hexdigest()[:16]
        c = load_cached(proj, key)
        if c:
            cached[idx] = c
            log(f'  {idx:2d}  {meta[idx]["dir"]:8s} cache')
        else:
            missing.append((idx, j, key))

    sem = asyncio.Semaphore(3)

    async def run():
        return await asyncio.gather(*(synth(sem, *j) for _, j, _ in missing))

    if missing:
        for (idx, j, key), (mp3, words) in zip(missing, asyncio.run(run())):
            x = decode(mp3)
            cached[idx] = (x, words)
            save_cached(proj, key, x, words)
            log(f'  {idx:2d}  {meta[idx]["dir"]:8s} {len(words):3d} palavras  {meta[idx]["text"][:64]}')
    results = [cached[i] for i in range(len(jobs))]

    pieces = [np.zeros(int(lead * SR_TTS))]
    t = lead
    prev_gap = gap0
    out_lines, out_words = [], []
    for i, ((x, words), m) in enumerate(zip(results, meta)):
        ln = lines[i]
        text = m['text']
        x, off = trim(x)
        words = [{'w': w['w'], 's': max(0.0, w['s'] - off), 'd': w['d']} for w in words]
        pauses = silences(x)

        # respiro de compasso marcado com "|" no texto original
        beat_times = []
        if '|' in str(ln['text']):
            toks = text.split()
            seen = 0
            for part in str(ln['text']).split('|')[:-1]:
                seen += len(clean_text(part).split())
                if 0 < seen < len(toks):
                    want = norm_word(toks[seen - 1])
                    idxs = [j for j, w in enumerate(words) if norm_word(w['w']) == want]
                    if idxs:
                        st = words[idxs[-1]]['s']
                        after = [p for p in pauses if p[0] >= st + 0.04]
                        beat_times.append(after[0][0] if after and after[0][0] < st + 1.0 else st + 0.22)

        targets = pause_targets(pauses, words, text.split()) if S.get('pauses', True) else [(e - s) for s, e in pauses]
        beat_ins = []
        for bt in beat_times:                          # | alonga a pausa mais proxima (ou insere)
            near = [k for k, (s, e) in enumerate(pauses) if s - 0.28 <= bt <= e + 0.28]
            if near:
                k = min(near, key=lambda k: abs((pauses[k][0] + pauses[k][1]) / 2 - bt))
                targets[k] = max(targets[k], 0.30)
            else:
                beat_ins.append(bt)
        x, marks = warp(x, pauses, targets, beat_ins)
        wtimes = [(w['w'], *map_times([w['s'], w['s'] + w['d']], marks)) for w in words]

        # respiracao antes da linha (se o vao anterior comporta)
        pre = np.zeros(0)
        use_breath = ln.get('breath', None)
        if use_breath is None:
            use_breath = i > 0 and prev_gap >= 0.34
        if args.no_breath:
            use_breath = False
        if use_breath:
            lvl = np.sqrt(np.mean(x * x) + 1e-12) * 0.42
            pre = breath(0.30 + (i % 3) * 0.04, lvl, 100 + i)
            pre = np.concatenate([pre, np.zeros(int(0.045 * SR_TTS))])

        speech_start = t + len(pre) / SR_TTS
        pieces.append(pre)
        pieces.append(x)
        speech_end = speech_start + len(x) / SR_TTS
        t = speech_end
        gap = float(ln.get('gap', gap0))
        gap = max(0.12 if len(pre) else 0.08, gap + np.random.default_rng(50 + i).uniform(-0.025, 0.025))
        pieces.append(np.zeros(int(gap * SR_TTS)))
        t += gap
        prev_gap = gap

        out_lines.append({'i': i, 'text': text, 'start': round(speech_start, 3),
                          'end': round(speech_end, 3), 'dur': round(speech_end - speech_start, 3)})
        for w, s, e in wtimes:
            out_words.append({'w': w, 'line': i, 's': round(speech_start + s, 3), 'e': round(speech_start + e, 3)})

    pieces.append(np.zeros(int(outro * SR_TTS)))
    y24 = np.concatenate(pieces)
    if not args.no_humanize:
        y = signal.resample_poly(y24, 2, 1)
        y = humanize(y)
    else:
        y = signal.resample_poly(y24, 2, 1)
        y *= 0.89 / (np.abs(y).max() + 1e-9)

    # palavras do script (grafia certa) alinhadas ao que a voz falou
    script_tokens = [(w, i) for i, ln in enumerate(lines) for w in clean_text(ln['text']).split() if norm_word(w)]
    same = len(script_tokens) == len(out_words) and all(
        norm_word(a[0]) == norm_word(b['w']) for a, b in zip(script_tokens, out_words))
    if not same:
        heard = [(w['w'], w['s'], w['e']) for w in out_words]
        times = align([w for w, _ in script_tokens], heard, 0.0, len(y) / SR)
        final_words = [{'w': w, 'line': i, 's': round(s, 3), 'e': round(e, 3)}
                       for (w, i), (s, e) in zip(script_tokens, times)]
    else:
        final_words = [{'w': w, 'line': i, 's': ow['s'], 'e': ow['e']}
                       for (w, i), ow in zip(script_tokens, out_words)]

    # cada palavra dentro da sua linha, sem sobreposicao
    by_line = {}
    for w in final_words:
        by_line.setdefault(w['line'], []).append(w)
    for i, ln in enumerate(out_lines):
        ws = by_line.get(i, [])
        lo, hi = ln['start'], ln['end']
        for w in ws:
            w['s'] = round(min(max(w['s'], lo), max(lo, hi - 0.03)), 3)
        for k, w in enumerate(ws):
            w['e'] = round(min(max(w['e'], w['s'] + 0.03), max(hi, w['s'] + 0.03)), 3)

    data = proj / 'data'
    data.mkdir(exist_ok=True)
    if (data / 'narration.wav').exists():
        shutil.copy2(data / 'narration.wav', data / 'narration.prev.wav')
    wavfile.write(data / 'narration.wav', SR, (np.clip(y, -1, 1) * 32767).astype(np.int16))
    dur = len(y) / SR
    (data / 'lines.json').write_text(json.dumps({'duration': round(dur, 3), 'voice': voice, 'speed': speed,
                                                 'engine': 'edge-tts', 'lines': out_lines}, indent=1), encoding='utf-8')
    (data / 'words.json').write_text(json.dumps(final_words, indent=1), encoding='utf-8')
    (data / 'words.txt').write_text('\n'.join(f"{w['s']:7.2f} {w['e']:7.2f}  L{w['line']:<2d} {w['w']}"
                                             for w in final_words), encoding='utf-8')
    (data / 'voice.json').write_text(json.dumps({'voice': voice, 'speed': speed, 'lead': lead, 'outro': outro,
                                                 'gap': gap0, 'lines': meta}, indent=1), encoding='utf-8')

    speech = sum(l['dur'] for l in out_lines)
    words = len(final_words)
    wpm = words / max(speech, .1) * 60
    log('')
    log(f'data/narration.wav  {dur:.2f} s  ({voice})  {words} palavras  ~{wpm:.0f} ppm')
    log('data/lines.json  data/words.json  data/voice.json  (words.json exato: NAO rode words.py)')
    if dur < 68:
        need = max(1, round((70.5 - dur) * wpm / 60))
        log(f'[ritmo] faltam ~{need} palavras para 68-72 s (ou aumente "gap"/"outro").')
    elif dur > 72.2:
        cut = max(1, round((dur - 70.5) * wpm / 60))
        log(f'[ritmo] sobram ~{cut} palavras para 68-72 s (corte ou reduza "gap").')
    log('proximo: node tools/capture.mjs check  ->  cues  ->  mix.py')


# ---------------------------------------------------------------- preview / casting
def sapi_preview(text, out):
    out = Path(out)
    if os.name != 'nt':
        return None
    ps = shutil.which('powershell') or shutil.which('pwsh')
    if not ps:
        return None
    script = (
        "Add-Type -AssemblyName System.Speech;"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        "$v = $s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name } | Where-Object { $_ -match 'Maria' } | Select-Object -First 1;"
        "if ($v) { $s.SelectVoice($v); $s.Rate = 0; $s.SetOutputToWaveFile($env:SAPI_OUT);"
        "$s.Speak([IO.File]::ReadAllText($env:SAPI_TXT, [Text.Encoding]::UTF8)); $s.Dispose(); 'ok' } else { 'no-voice' }"
    )
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        txt = out.with_suffix('.txt')
        txt.write_text(text, encoding='utf-8')
        env = dict(os.environ, SAPI_TXT=str(txt.resolve()), SAPI_OUT=str(out.resolve()))
        subprocess.run([ps, '-NoProfile', '-Command', script],
                       capture_output=True, text=True, timeout=60, env=env)
        txt.unlink(missing_ok=True)
        if out.exists() and out.stat().st_size > 1000:
            return out
    except Exception:
        if os.environ.get('DUB_DEBUG'):
            raise
    return None


def preview(args):
    require_edge()
    text = args.text or 'Voce sabia que o seu cerebro decide o que voce ve antes mesmo de voce perceber?'
    text = clean_text(text)
    outdir = SKILL / 'previews'
    outdir.mkdir(parents=True, exist_ok=True)
    dirs = ['gancho', 'explica', 'revela', 'brinca']
    voices = list(VOICES)
    if args.voice:
        voices = [voice_id(args.voice)]
    sem = asyncio.Semaphore(3)

    async def run():
        tasks = []
        for v in voices:
            base = VOICES[v][1]
            for d in dirs:
                rate, semis, vol = DIRS[d]
                pitch = int(round(base * (2 ** (semis / 12) - 1)))
                tasks.append((v, d, synth(sem, v, text, rate, pitch, vol)))
        return await asyncio.gather(*(t[2] for t in tasks)), tasks

    results, tasks = asyncio.run(run())
    cards = []
    for (v, d, _), (mp3, _w) in zip(tasks, results):
        p = outdir / f'{slug(v)}__{d}.mp3'
        p.write_bytes(mp3)
        cards.append((v, d, p.name))
    sapi = sapi_preview(text, outdir / 'hoje-sapi-maria.wav')
    html = ['<!doctype html><meta charset="utf-8"><title>Dublagem - casting</title>',
            '<style>body{background:#07060B;color:#E0D8E0;font:16px/1.5 system-ui,Segoe UI,sans-serif;margin:0;padding:40px}',
            'h1{color:#fff;font-size:26px;margin:0 0 6px}h2{color:#B9A6FF;font-size:15px;text-transform:uppercase;letter-spacing:1px;margin:34px 0 10px}',
            '.sub{color:#8f86a8;margin:0 0 26px}audio{width:100%;max-width:520px;margin:4px 0 14px}',
            '.row{padding:10px 14px;border-left:3px solid #7020F0;background:#0E0A1A;border-radius:8px;margin:8px 0}',
            '.tag{color:#8f86a8;font-size:13px}</style>',
            '<h1>Ponto Cego - casting de voz</h1>',
            f'<p class="sub">A mesma frase, em cada direcao. Escute de fone. Frase: <i>{text}</i></p>']
    if sapi:
        html += ['<h2>Hoje (SAPI Maria)</h2>',
                 f'<div class="row"><span class="tag">a voz atual, para comparar</span><audio controls src="{sapi.name}"></audio></div>']
    for v in voices:
        html.append(f'<h2>{v} <span class="tag">{VOICES[v][0]}</span></h2>')
        for vv, d, f in cards:
            if vv != v:
                continue
            html.append(f'<div class="row"><span class="tag">{d}</span><audio controls src="{f}"></audio></div>')
    if (outdir / 'antes-depois.html').exists():
        html.append('<p class="tag" style="margin-top:34px"><a style="color:#B9A6FF" href="antes-depois.html">'
                    'Ouvir tambem o antes x depois (Maria x Francisca, mesma fala)</a></p>')
    (outdir / 'index.html').write_text('\n'.join(html), encoding='utf-8')
    log(f'previews em {outdir / "index.html"}')
    if args.open:
        subprocess.Popen(['cmd', '/c', 'start', '', str(outdir / 'index.html')])
    else:
        log('abra o index.html no navegador para ouvir')


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description='Dublagem humana (edge-tts) para shorts')
    ap.add_argument('project', nargs='?')
    ap.add_argument('--voice'); ap.add_argument('--speed', type=float)
    ap.add_argument('--no-humanize', action='store_true'); ap.add_argument('--no-breath', action='store_true')
    ap.add_argument('--preview', action='store_true'); ap.add_argument('--text'); ap.add_argument('--open', action='store_true')
    ap.add_argument('--voices', action='store_true'); ap.add_argument('--dirs', action='store_true')
    a = ap.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if a.voices:
        for k, (label, base) in VOICES.items():
            print(f'{k:34s} {label}')
        return
    if a.dirs:
        for k, (r, s, v) in DIRS.items():
            print(f'{k:8s} rate {r:+3d}%  pitch {s:+.1f} st  vol {v:+3d}%')
        return
    if a.preview:
        preview(a)
        return
    if not a.project:
        ap.error('informe o projeto (ou use --preview)')
    proj = Path(a.project)
    if not (proj / 'script.json').exists():
        raise SystemExit(f'{proj}/script.json nao existe')
    generate(proj, a)


if __name__ == '__main__':
    main()
