#!/usr/bin/env python3
"""Genera panel/app/datos.json: los datos de la app interactiva de la cartera (pedida por Ale el 18/12/2026).

La app (panel/app/index.html, página fija) lee datos.json y muestra:
  - rentabilidad y volatilidad por año natural, en lo que va de año y desde el inicio (cartera y los 3 índices),
  - las posiciones con su peso y su PyG,
  - al pulsar una posición: la tesis completa (en pocas palabras, tesis, condiciones de invalidación), los 4 escenarios
    con su probabilidad y retorno al precio de hoy, el precio objetivo y el historial de revisiones.

Cada noche (CIERRE), después de `estado --cierre`:
  python3 scripts/app.py
y republicar con Artifact: url = config/panel.json → app.url, file_path = panel/app/index.html,
files = {"datos.json": "panel/app/datos.json"}.
"""
import csv, json, math, os, re, subprocess, sys
from datetime import datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH = [("bench_principal", "principal"), ("bench_secundario", "secundario"), ("bench_control", "control")]


def P(*a): return os.path.join(ROOT, *a)


def leer_json(p, defecto=None):
    try:
        with open(P(p), encoding="utf-8") as f: return json.load(f)
    except Exception: return defecto


def stats(serie, ref):
    """serie: [(fecha, valor)] de cierres; ref: valor de partida (cierre anterior al periodo)."""
    if not serie or not ref: return None
    vals = [ref] + [v for _, v in serie]
    rets = [vals[i] / vals[i - 1] - 1 for i in range(1, len(vals)) if vals[i - 1]]
    vol = None
    if len(rets) >= 5:
        m = sum(rets) / len(rets)
        vol = math.sqrt(sum((r - m) ** 2 for r in rets) / (len(rets) - 1)) * math.sqrt(252)
    pico, dd = vals[0], 0.0
    for v in vals:
        pico = max(pico, v); dd = min(dd, v / pico - 1)
    return {"rent": round(vals[-1] / ref - 1, 5), "vol": round(vol, 5) if vol is not None else None,
            "max_dd": round(dd, 5), "dias": len(rets), "desde": serie[0][0], "hasta": serie[-1][0]}


def rendimientos():
    filas = list(csv.DictReader(open(P("ledger/historico.csv"), encoding="utf-8")))
    cols = [("valor_total_eur", "cartera")] + BENCH
    series = {k: [(r["fecha"], float(r[c])) for r in filas if r.get(c)] for c, k in cols}
    out = {"periodos": [], "curva": [{"fecha": r["fecha"], **{k: float(r[c]) for c, k in cols if r.get(c)}} for r in filas]}
    inicio = filas[0]["fecha"] if filas else ""
    anos = sorted({r["fecha"][:4] for r in filas[1:]})
    hoy = datetime.now().strftime("%Y")
    def periodo(nombre, clave, desde, hasta):
        fila = {"nombre": nombre, "clave": clave}
        for k, s in series.items():
            previos = [v for f, v in s if f < desde]
            dentro = [(f, v) for f, v in s if desde <= f <= hasta]
            fila[k] = stats(dentro, previos[-1] if previos else None)
        return fila
    for a in anos:
        primero = max(inicio, f"{a}-01-01")
        nombre = a + (" (en curso)" if a == hoy else "") + (f" · desde el {datetime.strptime(inicio, '%Y-%m-%d'):%d/%m}" if a == inicio[:4] else "")
        out["periodos"].append(periodo(nombre, a, f"{a}-01-01" if a != inicio[:4] else filas[1]["fecha"], f"{a}-12-31"))
    out["ytd"] = periodo(f"En lo que va de {hoy}", "ytd", f"{hoy}-01-01" if hoy != inicio[:4] else (filas[1]["fecha"] if len(filas) > 1 else inicio), f"{hoy}-12-31")
    out["inicio"] = periodo("Desde el inicio", "total", filas[1]["fecha"] if len(filas) > 1 else inicio, "9999-12-31")
    out["fecha_inicio"] = inicio
    return out


def secciones(txt):
    partes, actual, buf = {}, None, []
    for linea in txt.splitlines():
        m = re.match(r"^## (.+)", linea)
        if m:
            if actual: partes[actual] = "\n".join(buf).strip()
            actual, buf = m.group(1).strip(), []
        elif actual: buf.append(linea)
    if actual: partes[actual] = "\n".join(buf).strip()
    return partes


def tabla_md(txt):
    filas = [l for l in txt.splitlines() if l.strip().startswith("|")]
    if len(filas) < 2: return []
    cab = [c.strip() for c in filas[0].strip().strip("|").split("|")]
    out = []
    for l in filas[2:]:
        celdas = [c.strip() for c in l.strip().strip("|").split("|")]
        out.append(dict(zip(cab, celdas)))
    return out


def buscar(sec, prefijo):
    for k, v in sec.items():
        if k.lower().startswith(prefijo.lower()): return v
    return ""


def tesis(ticker, precio):
    path = P("tesis", f"{ticker}.md")
    if not os.path.exists(path): return {}
    txt = open(path, encoding="utf-8").read()
    sec = secciones(txt)
    cab = {}
    for l in txt.split("\n## ")[0].splitlines():
        for k, v in re.findall(r"\*\*(.+?):\*\*\s*([^·*]+?)(?=\s*·\s*\*\*|$)", l):
            cab[k.strip()] = v.strip()
    resumen = {}
    for l in buscar(sec, "En pocas palabras").splitlines():
        r = re.match(r"\s*-\s*\*\*(.+?):\*\*\s*(.+)", l)
        if r: resumen[r.group(1).strip()] = r.group(2).strip()
    esc_txt = buscar(sec, "Escenarios")
    relatos = {}
    for f in tabla_md(esc_txt.split("```")[0]):
        nombre = (f.get("Escenario") or "").lower()
        for k in ("desastre", "bajista", "base", "alcista"):
            if k in nombre: relatos[k] = {"relato": f.get("Relato", ""), "metrica": next((v for c, v in f.items() if c.lower().startswith("métrica")), "")}
    intro = esc_txt.split("|")[0].strip() if "|" in esc_txt else ""
    try:
        out = subprocess.run([sys.executable, P("scripts/ev.py"), path, str(precio), "--precio", "--residual"],
                             capture_output=True, text=True, timeout=120).stdout
        ev = json.loads(out)
    except Exception:
        ev = {}
    bloque = re.search(r"```ev\s*\n(.*?)```", txt, re.S)
    escritos = json.loads(bloque.group(1)).get("escenarios", {}) if bloque else {}
    com = ev.get("comite") or {}
    pro = ev.get("propio") or {}
    fuente = com if com else pro
    escenarios = []
    for k in ("desastre", "bajista", "base", "alcista"):
        e = escritos.get(k, {}); hoy = (ev.get("escenarios") or {}).get(k, {})  # hoy: sin dividendos pagados y tras splits
        escenarios.append({"clave": k, "prob_tesis": e.get("prob"), "prob": (fuente.get("probs") or {}).get(k, e.get("prob")),
                           "precio_3a": hoy.get("precio_3a", e.get("precio_3a")), "dividendos_3a": hoy.get("dividendos_3a", e.get("dividendos_3a")),
                           "retorno_3a": (fuente.get("retornos_3a") or {}).get(k), **relatos.get(k, {})})
    return {
        "estado": cab.get("Estado", ""), "isin": cab.get("ISIN", ""), "ultima_revision": cab.get("Última revisión", ""),
        "proximos_resultados": cab.get("Próximos resultados", ""),
        "resumen": resumen, "tesis_md": buscar(sec, "Tesis"), "invalidacion_md": buscar(sec, "Condiciones de invalidación"),
        "escenarios_intro": intro, "escenarios": escenarios,
        "horizonte_anos": ev.get("horizonte_anos"), "tir_hoy": com.get("tir_final", pro.get("tir")), "tir_propia_hoy": pro.get("tir"),
        "tir_valorador_neta": com.get("tir_valorador_neta"), "asimetria": fuente.get("asimetria"),
        "prob_desastre_comite": com.get("prob_desastre_usada"), "regla_comite": com.get("regla"),
        "retorno_esperado_3a": pro.get("retorno_esperado_3a"),
        "objetivo": ev.get("precio_objetivo") or {}, "precio_tesis": ev.get("precio_tesis"),
        "historial": tabla_md(buscar(sec, "Historial de revisiones")),
        "decision_md": buscar(sec, "Decisión"),
    }


def main():
    est = leer_json("ledger/cartera.json", {})
    reglas = leer_json("config/reglas.json", {})
    umbral = reglas.get("ev", {})
    pos = []
    for p in est.get("posiciones", []):
        t = tesis(p["ticker"], p["precio"])
        lotes = p.get("lotes") or []
        pos.append({k: p.get(k) for k in ("ticker", "nombre", "mercado", "sector", "pais", "cantidad", "precio", "precio_medio",
                                          "unidad_precio", "coste_eur", "valor_eur", "pyg_eur", "pyg_pct", "var_dia_pct",
                                          "peso", "provisional", "dividendos_y_realizado_eur")}
                   | {"compra": (lotes[0].get("fecha") or "")[:10] if lotes else "", "tesis": t})
    datos = {
        "generado": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "valoracion": {k: est.get(k) for k in ("actualizado", "valor_total_eur", "invertido_eur", "caja_eur", "caja_por_divisa",
                                               "aportado_eur", "rentabilidad", "n_posiciones", "realizado_eur", "benchmarks")},
        "rendimientos": rendimientos(),
        "posiciones": pos,
        "reglas": {"peso_max": reglas.get("peso_max_posicion", 0.15), "max_valores": reglas.get("max_valores", 20),
                   "tir_euro": umbral.get("tir_min_zona_euro"), "tir_fuera": umbral.get("tir_min_fuera_euro"),
                   "tir_residual_min": reglas.get("venta", {}).get("tir_residual_min")},
    }
    os.makedirs(P("panel/app"), exist_ok=True)
    with open(P("panel/app/datos.json"), "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, separators=(",", ":"))
    print(f"panel/app/datos.json: {len(pos)} posiciones, {len(datos['rendimientos']['curva'])} cierres, "
          f"{os.path.getsize(P('panel/app/datos.json')) // 1024} KB")


if __name__ == "__main__":
    main()
