"""Descarga datos crudos del presupuesto CABA y del IPCBA.

Estrategia: cada archivo tiene una URL estable hardcodeada. Si la descarga
falla, mantiene la versión local previa (que viene committeada en el repo)
para que el build no rompa por una caída temporal del CDN.

Fuentes:
  - data.buenosaires.gob.ar — CSVs ejecutados 2020-2025 + ZIP histórico 2013-2019 + XLSX sancionado 2026
  - estadisticaciudad.gob.ar — XLSX IPCBA empalmado (mensual, base 2021=100)

Salida: archivos en data/ que build_budget_data.py espera.
"""
import os, sys, time, requests

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, 'data')
os.makedirs(DATA, exist_ok=True)

H = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                  '(KHTML, like Gecko) Chrome/120.0 Safari/537.36',
    'Accept': '*/*',
}
TIMEOUT = 60

BA = 'https://cdn.buenosaires.gob.ar/datosabiertos/datasets/ministerio-de-economia-y-finanzas'

# Cada entrada: (URL remota, nombre archivo local en data/)
ARCHIVOS = [
    # ZIP histórico 2013-2019 (~30 MB, estable, sólo si falta)
    (f'{BA}/presupuesto-ejecutado/historico_presupuesto_separados_por_cuatrimestres.zip',
     'historico_2013_2019.zip'),
    # CSVs ejecutados 2020-2025: cierre anual (Q4) + trimestres parciales Q1-Q3
    # (devengado acumulado al trimestre — permiten comparar 1T vs 1T entre años).
    # Patrón de nombre: 2020-2021 usan sufijo "-trimestre", 2022+ no.
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2020-1-trimestre.csv', 'pe-2020-1.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2020-2-trimestre.csv', 'pe-2020-2.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2020-3-trimestre.csv', 'pe-2020-3.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2020-4-trimestre.csv', 'pe-2020-4.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2021-1-trimestre.csv', 'pe-2021-1.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2021-2-trimestre.csv', 'pe-2021-2.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2021-3-trimestre.csv', 'pe-2021-3.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2021-4-trimestre.csv', 'pe-2021-4.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2022-1.csv',           'pe-2022-1.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2022-2.csv',           'pe-2022-2.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2022-3.csv',           'pe-2022-3.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2022-4.csv',           'pe-2022-4.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2023-1.csv',           'pe-2023-1.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2023-2.csv',           'pe-2023-2.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2023-3.csv',           'pe-2023-3.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2023-4.csv',           'pe-2023-4.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2024-1.csv',           'pe-2024-1.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2024-2.csv',           'pe-2024-2.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2024-3.csv',           'pe-2024-3.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2024-4.csv',           'pe-2024-4.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2025-1.csv',           'pe-2025-1.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2025-2.csv',           'pe-2025-2.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2025-3.csv',           'pe-2025-3.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2025-4.csv',           'pe-2025-4.csv'),
    # CSV ejecutado 2026 trimestres parciales (1T disponible; 2T/3T/4T en orden de publicación
    # — las que no existan aún devolverán 404 y se ignoran; cuando se publiquen, se descargan
    # automáticamente sin tocar el código).
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2026-1.csv',           'pe-2026-1.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2026-2.csv',           'pe-2026-2.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2026-3.csv',           'pe-2026-3.csv'),
    (f'{BA}/presupuesto-ejecutado/presupuesto-ejecutado-2026-4.csv',           'pe-2026-4.csv'),
    # XLSX sancionado 2026 (Ley 6929)
    (f'{BA}/presupuesto-sancionado/presupuesto-sancionado-2026.xlsx',          'presupuesto-sancionado-2026.xlsx'),
    # XLSX IPCBA empalmado (base 2021=100, mensual, jul-2012 → presente)
    ('https://www.estadisticaciudad.gob.ar/eyc/wp-content/uploads/2026/02/IPCBA_base_2021100-Nivel_general_empalme.xlsx',
     'IPCBA_empalmado.xlsx'),
]

def descargar(url, dest):
    """Descarga url → dest. Si falla, retorna False sin tocar el archivo previo."""
    print(f'  → {os.path.basename(dest)} ... ', end='', flush=True)
    try:
        r = requests.get(url, headers=H, timeout=TIMEOUT, stream=True)
        r.raise_for_status()
        tmp = dest + '.tmp'
        with open(tmp, 'wb') as f:
            for chunk in r.iter_content(chunk_size=65536):
                if chunk: f.write(chunk)
        os.replace(tmp, dest)
        print(f'OK ({os.path.getsize(dest):,} bytes)')
        return True
    except Exception as e:
        print(f'FAIL ({type(e).__name__}: {e})')
        if os.path.exists(dest):
            print(f'    (manteniendo versión previa de {os.path.basename(dest)})')
        return False

def alternativas(url, fname):
    """URLs alternativas para un pe-YYYY-Q.csv: BA Data a veces publica el trimestre en otra carpeta
    (p. ej. 2026-3T quedó en presupuesto-ejecutado-2026/ en vez de presupuesto-ejecutado/), así que
    se prueba esa carpeta y, si tampoco está, se busca la URL en la API de BA Data (CKAN)."""
    import re
    m = re.match(r'pe-(\d{4})-(\d)\.csv$', fname)
    if not m:
        return []
    y, q = m.groups()
    alts = [url.replace('/presupuesto-ejecutado/', f'/presupuesto-ejecutado-{y}/')]
    try:
        r = requests.get('https://data.buenosaires.gob.ar/api/3/action/package_show?id=presupuesto-ejecutado',
                         headers=H, timeout=TIMEOUT)
        for res in r.json()['result']['resources']:
            u = res.get('url') or ''
            u = u[u.find('http'):] if 'http' in u else u      # a veces viene con un prefijo «None»
            if u.lower().endswith(f'presupuesto-ejecutado-{y}-{q}.csv') and u not in alts and u != url:
                alts.append(u)
    except Exception as e:
        print(f'    (API de BA Data no disponible: {type(e).__name__})')
    return alts


def descargar_ipcba(dest):
    """IDECBA sube el XLSX del IPCBA en la carpeta del mes en que lo publica por primera vez y después lo
    pisa en el mismo lugar (el de 2026/09 ya trae hasta octubre), así que una URL fija queda vieja.
    Se prueban las carpetas de los últimos 18 meses, de la más nueva a la más vieja, y se queda con el
    archivo que traiga el último mes. Si la carpeta no existe el sitio redirige a la portada (HTML):
    se descarta todo lo que no sea un XLSX (empieza con PK)."""
    import datetime, io
    from openpyxl import load_workbook
    hoy = datetime.date.today()
    mejor, mejor_fin = None, None
    for k in range(18):
        y, m = hoy.year, hoy.month - k
        while m <= 0:
            y, m = y - 1, m + 12
        url = (f'https://www.estadisticaciudad.gob.ar/eyc/wp-content/uploads/{y}/{m:02d}/'
               'IPCBA_base_2021100-Nivel_general_empalme.xlsx')
        try:
            r = requests.get(url, headers=H, timeout=TIMEOUT, allow_redirects=False)
        except Exception:
            continue
        if r.status_code != 200 or not r.content.startswith(b'PK'):
            continue
        try:
            ws = load_workbook(io.BytesIO(r.content), read_only=True, data_only=True).worksheets[0]
            fin = max(c[0] for c in ws.iter_rows(values_only=True) if isinstance(c[0], datetime.datetime))
        except Exception:
            continue
        print(f'  · IPCBA {y}/{m:02d}: datos hasta {fin:%Y-%m}')
        if mejor_fin is None or fin > mejor_fin:
            mejor, mejor_fin = r.content, fin
        else:
            break                       # las carpetas más viejas no van a traer algo más nuevo
    if mejor is None:
        print('  → IPCBA_empalmado.xlsx ... FAIL (manteniendo versión previa)')
        return False
    with open(dest + '.tmp', 'wb') as f:
        f.write(mejor)
    os.replace(dest + '.tmp', dest)
    print(f'  → IPCBA_empalmado.xlsx ... OK (hasta {mejor_fin:%Y-%m})')
    return True


def main():
    print(f'Descargando datos a {DATA}/...')
    ok = 0
    fail = 0
    for url, fname in ARCHIVOS:
        dest = os.path.join(DATA, fname)
        # ZIP histórico: skip si ya existe (datos 2013-2019 son inmutables)
        if fname == 'historico_2013_2019.zip' and os.path.exists(dest):
            print(f'  → {fname} ... presente, skip')
            ok += 1
            continue
        if fname == 'IPCBA_empalmado.xlsx':
            if descargar_ipcba(dest):
                ok += 1
            else:
                fail += 1
            continue
        if descargar(url, dest) or any(descargar(u, dest) for u in alternativas(url, fname)):
            ok += 1
        else:
            fail += 1
        time.sleep(0.3)
    print(f'\nDescarga completa: {ok} OK, {fail} fail')
    # No abortamos si fail>0: build_budget_data.py usa lo que haya.
    return 0

if __name__ == '__main__':
    sys.exit(main())
