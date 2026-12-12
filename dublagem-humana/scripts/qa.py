"""QA objetivo da dublagem: mede o que o ouvido sente (energia, variacao de tom, ritmo).

  python qa.py <projeto>                     relatorio da narracao do projeto
  python qa.py <projeto> --compare antigo.wav  antes/depois lado a lado
  python qa.py <projeto> --json               so o json

Criterios calibrados para short PT-BR falado (~70 s):
  duracao 66-74 s (alvo do canal 68-72) · 120-180 palavras/min · variacao de F0 >= 1.8 st
  pausa media 0.20-0.55 s · pico -1..-3 dBFS · sem clipping · ~-16 LUFS
"""
import argparse, json, re, shutil, subprocess, sys
from pathlib import Path

import numpy as np

SR = 48000


def ffmpeg():
    return shutil.which('ffmpeg') or str(Path.home() / '.faceless-shorts' / 'bin' / 'ffmpeg.exe')


def load(path):
    r = subprocess.run([ffmpeg(), '-v', 'error', '-i', str(path), '-f', 'f32le', '-ac', '1',
                        '-ar', str(SR), '-'], capture_output=True)
    if r.returncode != 0:
        raise SystemExit(f'nao consegui ler {path}: {r.stderr.decode("utf-8", "replace")[:200]}')
    return np.frombuffer(r.stdout, dtype=np.float32).astype(np.float64)


def f0_track(x):
    """autocorrelacao por quadro; devolve f0 (Hz) e clareza das partes vozeadas"""
    n, hop = int(0.040 * SR), int(0.020 * SR)
    win = np.hanning(n)
    f0, clar = [], []
    for i in range(0, len(x) - n, hop):
        xw = x[i:i + n] * win
        e = np.mean(xw * xw)
        if e < 1e-6:
            continue
        spec = np.fft.rfft(xw, 2 * n)
        ac = np.fft.irfft(np.abs(spec) ** 2)[:n]
        ac /= ac[0] + 1e-12
        lo, hi = int(SR / 400), int(SR / 70)
        if hi >= n:
            continue
        k = lo + int(np.argmax(ac[lo:hi]))
        c = float(ac[k])
        if c > 0.30:
            f0.append(SR / k)
            clar.append(c)
    return np.array(f0), np.array(clar)


def pauses(x, min_len=0.12):
    hop = int(0.01 * SR)
    n = len(x) // hop
    rms = np.sqrt(np.mean(x[:n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    thr = max(10 ** (-38 / 20), np.abs(x).max() * 0.004)
    q = rms < thr
    out, st = [], None
    for i, v in enumerate(q):
        if v and st is None:
            st = i
        if (not v or i == n - 1) and st is not None:
            s, e = st * 0.01, i * 0.01
            if e - s >= min_len and s > 0.15 and e < len(x) / SR - 0.15:
                out.append(e - s)
            st = None
    return np.array(out) if out else np.zeros(0)


def voiced_seconds(x):
    hop = int(0.01 * SR)
    n = len(x) // hop
    if n < 2:
        return len(x) / SR
    rms = np.sqrt(np.mean(x[:n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    thr = max(10 ** (-38 / 20), np.abs(x).max() * 0.004)
    return float(np.sum(rms >= thr)) * hop / SR


def loudness(path):
    try:
        r = subprocess.run([ffmpeg(), '-hide_banner', '-i', str(path), '-af',
                            'loudnorm=print_format=json', '-f', 'null', '-'], capture_output=True, text=True)
        m = re.search(r'\{[^{}]*"input_i"[^{}]*\}', r.stderr, re.S)
        if m:
            return float(json.loads(m.group(0))['input_i'])
    except Exception:
        pass
    return None


def metrics(path, words=0, speech_s=None):
    x = load(path)
    dur = len(x) / SR
    peak = np.abs(x).max() + 1e-12
    rms = np.sqrt(np.mean(x * x) + 1e-12)
    f0, clar = f0_track(x)
    sat = voiced_seconds(x)
    M = {'file': str(path), 'dur': round(dur, 2), 'speech_s': round(sat, 2), 'peak_db': round(20 * np.log10(peak), 2),
         'rms_db': round(20 * np.log10(rms), 2), 'crest_db': round(20 * np.log10(peak / rms), 2),
         'clip': int(np.sum(np.abs(x) > 0.999)), 'words': words,
         'lufs': loudness(path)}
    if len(f0) > 20:
        med = np.median(f0)
        st = 12 * np.log2(f0 / med)
        M['f0_med'] = round(float(med), 1)
        M['f0_range_st'] = round(float(np.percentile(st, 90) - np.percentile(st, 10)), 2)
        M['f0_spread_st'] = round(float(1.4826 * np.median(np.abs(st - np.median(st)))), 2)
        M['voiced_pct'] = round(100 * len(f0) / max(1, int(dur / 0.02)), 1)
    p = pauses(x)
    M['pause_n'] = int(len(p))
    M['pause_mean'] = round(float(p.mean()), 2) if len(p) else 0.0
    M['pause_max'] = round(float(p.max()), 2) if len(p) else 0.0
    if words and sat > 0:
        M['wpm'] = round(words / sat * 60)
    return M


def verdict(m):
    rows = []
    d = m['dur']
    rows.append(('duracao', f'{d:.1f} s', '68-72 s', 'PASS' if 68 <= d <= 72.2 else ('WARN' if 66 <= d <= 74 else 'FAIL')))
    if m.get('wpm'):
        w = m['wpm']
        rows.append(('ritmo', f'{w} ppm', '125-200 ppm', 'PASS' if 125 <= w <= 200 else ('WARN' if 110 <= w <= 215 else 'FAIL')))
    if m.get('f0_range_st') is not None:
        v = m['f0_range_st']
        rows.append(('variacao de tom', f'{v:.1f} st', '>= 1.8 st (animado)', 'PASS' if v >= 1.8 else ('WARN' if v >= 1.1 else 'FAIL')))
        s = m['f0_spread_st']
        rows.append(('expressividade', f'{s:.1f} st', '>= 1.2 st', 'PASS' if s >= 1.2 else ('WARN' if s >= 0.8 else 'FAIL')))
    if m.get('pause_mean') is not None:
        v = m['pause_mean']
        rows.append(('pausa media', f'{v:.2f} s', '0.20-0.55 s', 'PASS' if 0.20 <= v <= 0.55 else 'WARN'))
        rows.append(('maior pausa', f'{m["pause_max"]:.2f} s', '<= 1.10 s', 'PASS' if m['pause_max'] <= 1.10 else 'WARN'))
    rows.append(('pico', f'{m["peak_db"]:.1f} dBFS', '-3..-1 dBFS', 'PASS' if -3.0 <= m['peak_db'] <= -0.9 else 'WARN'))
    rows.append(('dinamica', f'{m["crest_db"]:.1f} dB', '8-18 dB', 'PASS' if 8 <= m['crest_db'] <= 18 else 'WARN'))
    rows.append(('clipping', str(m['clip']), '0 amostras', 'PASS' if m['clip'] == 0 else 'FAIL'))
    if m.get('lufs') is not None and -60 < m['lufs'] < 0:
        v = m['lufs']
        rows.append(('loudness', f'{v:.1f} LUFS', '-17..-14 LUFS', 'PASS' if -17 <= v <= -14 else 'WARN'))
    return rows


def print_table(title, rows):
    print(f'\n{title}')
    for name, val, target, st in rows:
        mark = {'PASS': 'ok  ', 'WARN': '~   ', 'FAIL': 'X   '}[st]
        print(f'  {mark}{name:16s} {val:>10s}   alvo {target}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('project')
    ap.add_argument('--compare')
    ap.add_argument('--compare-words', type=int)
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    P = Path(a.project)
    wav = P / 'data' / 'narration.wav'
    if not wav.exists():
        raise SystemExit(f'{wav} nao existe: rode dub.py primeiro')
    words, speech = 0, None
    try:
        lj = json.loads((P / 'data' / 'lines.json').read_text(encoding='utf-8-sig'))
        speech = sum(l['dur'] for l in lj['lines'])
        words = len(json.loads((P / 'data' / 'words.json').read_text(encoding='utf-8-sig')))
    except Exception:
        pass
    m = metrics(wav, words, speech)
    rows = verdict(m)
    if a.json:
        print(json.dumps({'current': m, 'checks': rows}, indent=1, ensure_ascii=False))
        return
    print(f'QA de dublagem - {P.resolve().name}')
    print_table('AGORA', rows)
    fails = sum(1 for r in rows if r[3] == 'FAIL')
    warns = sum(1 for r in rows if r[3] == 'WARN')
    print(f'\n{fails} falha(s), {warns} aviso(s). ' + ('Dublagem pronta para o mix.' if not fails else 'Corrija antes de renderizar.'))
    if a.compare:
        old = Path(a.compare)
        if old.exists():
            mo = metrics(old, a.compare_words or words, speech)
            ro = verdict(mo)
            print_table('ANTES (referencia)', ro)
            keys = [('duracao', 'dur'), ('ritmo', 'wpm'), ('variacao de tom', 'f0_range_st'),
                    ('expressividade', 'f0_spread_st'), ('pausa media', 'pause_mean'), ('dinamica', 'crest_db')]
            print('\nANTES -> DEPOIS')
            for label, k in keys:
                if mo.get(k) is None or m.get(k) is None:
                    continue
                v0, v1 = mo[k], m[k]
                arrow = 'melhor' if (k in ('f0_range_st', 'f0_spread_st', 'wpm') and v1 > v0) else 'igual' if abs(v1 - v0) < 0.01 else ''
                print(f'  {label:16s} {str(v0):>8s} -> {str(v1):>8s}  {arrow}')
        else:
            print(f'[aviso] {old} nao existe')


if __name__ == '__main__':
    main()
