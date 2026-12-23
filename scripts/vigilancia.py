#!/usr/bin/env python3
"""Vigilancia diaria de TODAS las tesis al precio de hoy (pedido por Ale el 23/12/2026).

Uso: python3 scripts/vigilancia.py        (APERTURA_UE, después de `validar`; ~1 minuto, sin búsquedas web)

Antes solo se miraban a diario dos o tres candidatas y las demás descartadas quedaban olvidadas. Recalcula con ev.py cada
tesis, sin tocar escenarios ni probabilidades, y escribe plan/vigilancia.md:
  · 🔔 En precio: cumple las reglas de TIR, desastre y asimetría. Mira además capitalización y volumen de hoy (Yahoo), el grupo
    financiero y si la tesis dice que falla un filtro duro (el 22/12 ev.py dio el visto bueno a Dunelm, que vale < 2.000 M€).
  · 👀 Cerca: entraría con una caída del 10% o menos. «Entra con ≤» es el precio más alto que cumple todo.
  · Posiciones: TIR que les queda y si toca vender o se podría ampliar.
Es un aviso, no una orden: comprar o vender exige lo de siempre (comité, filtros, caja; CLAUDE.md, secciones 3 y 3.2).
"""
import glob, json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import cartera as C
import ev as E

CERCA = 0.10  # solo presentación: qué se enseña como «cerca»

def cumple(ev, precio, ev_datos):
    r = E.evaluar(ev, precio, **ev_datos); return (r.get("comite") or r["propio"])["compra_ok"]

def precio_entrada(ev, precio, ev_datos):
    """Precio más alto (hasta el de hoy) con el que cumple todas las reglas de ev.py; None si ni a mitad de precio."""
    if cumple(ev, precio, ev_datos): return precio
    lo, hi = precio * 0.5, precio
    if not cumple(ev, lo, ev_datos): return None
    for _ in range(18):
        m = (lo + hi) / 2
        if cumple(ev, m, ev_datos): lo = m
        else: hi = m
    return lo

def falla_en_tesis(txt):
    """La sección Decisión de la tesis dice que falla un filtro duro."""
    m = re.search(r"^## Decisión[^\n]*\n(.*?)(?=^## |\Z)", txt, re.S | re.M)
    return bool(m and re.search(r"\b(falla|incumple)\b[^.;:]{0,40}\bfiltro", m.group(1), re.I))

def analizar(path, tenidas):
    ev = E.extraer(path); t = ev["ticker"]; precio = C.cotizacion(t)["precio"]
    pagados, factor = C.eventos_desde(t, ev["fecha"]); fvc = E.fecha_valorador(ev)
    datos = {"pagados": pagados, "factor": factor, "desde_vc": C.eventos_desde(t, fvc) if fvc != ev["fecha"] else (pagados, factor)}
    txt = open(path, encoding="utf-8").read(); r = E.evaluar(ev, precio, **datos); c = r.get("comite")
    out = {"ticker": t, "nombre": re.match(r"# (.+?) \(", txt).group(1).strip(), "mercado": ev["mercado"], "precio": precio,
           "tir": c["tir_final"] if c else r["propio"]["tir"], "comite": c["fecha"] if c else None, "umbral": r["propio"]["umbral_tir"],
           "ok": (c or r["propio"])["compra_ok"], "falla": [k for k, v in (c or r["propio"])["cumple"].items() if not v],
           "filtro_tesis": falla_en_tesis(txt), "tenida": t in tenidas}
    if out["tenida"]: out["residual"] = E.evaluar(ev, precio, residual=True, **datos)["residual"]
    else: out["entrada"] = precio_entrada(ev, precio, datos)
    return out

def pegas(x, sectores, yahoo):
    """Motivos, aparte de la TIR, por los que hoy no se podría comprar un valor nuevo."""
    p = []; F = C.REGLAS["filtros_duros"]
    if x["filtro_tesis"]: p.append("la tesis dice que falla un filtro duro")
    try:
        r = yahoo.resumen(x["ticker"]); import cribado as K
        cap, vol = K.v(r.get("price", {}), "marketCap"), K.v(r.get("summaryDetail", {}), "averageVolume")
        m = C.MERCADOS[x["mercado"]]  # Yahoo da la capitalización de Londres en libras y el precio en peniques
        if cap is None: p.append("sin capitalización en Yahoo: compruébala")
        elif cap * C.eur_por(m["divisa"]) < F["capitalizacion_min_eur"]: p.append(f"capitalización {cap * C.eur_por(m['divisa']) / 1e6:,.0f} M€ (mínimo 2.000)".replace(",", ".", 1))
        if vol and vol * x["precio"] * C.eur_por(m["unidad_precio"]) < F["volumen_medio_diario_min_eur"]: p.append("volumen < 2 M€/día")
    except Exception as e: p.append(f"filtros sin comprobar ({str(e)[:40]})")
    if sectores.get(x["ticker"]) and C.grupo_saturado(x["ticker"], sectores[x["ticker"]]): p.append("grupo financiero lleno")
    return p

def main():
    import csv, ficha as F
    est = json.load(open(os.path.join(ROOT, "ledger/cartera.json"))); tenidas = {p["ticker"] for p in est["posiciones"]}
    sectores = {u["ticker"]: u["sector"] for u in csv.DictReader(open(os.path.join(ROOT, "config/universo.csv"), encoding="utf-8"))}
    C.fx_eur(); filas, errores = [], []
    def uno(p):
        try: return analizar(p, tenidas)
        except (Exception, SystemExit) as e: return f"{os.path.basename(p)[:-3]}: {str(e)[:80]}"
    with ThreadPoolExecutor(4) as ex:
        for r in ex.map(uno, sorted(glob.glob(os.path.join(ROOT, "tesis/*.md")))): (errores if isinstance(r, str) else filas).append(r)
    libres = sorted((x for x in filas if not x["tenida"]), key=lambda x: -(x["entrada"] / x["precio"] if x["entrada"] else 0))
    cerca = [x for x in libres if x["entrada"] and x["entrada"] >= x["precio"] * (1 - CERCA)]
    yahoo = None
    if cerca:
        import cribado
        try: yahoo = cribado.Yahoo()
        except Exception as e: errores.append(f"Yahoo (capitalización): {str(e)[:60]}")
    for x in cerca: x["pegas"] = pegas(x, sectores, yahoo)
    px = lambda v, x: F.px(v, C.MERCADOS[x["mercado"]]["unidad_precio"]); pct = lambda v: F.pct(v).lstrip("+")
    com = lambda x: f"comité del {x['comite'][8:10]}/{x['comite'][5:7]}" if x["comite"] else "**sin comité**"
    buenas = [x for x in cerca if x["ok"] and not x["pegas"]]; malas = [x for x in cerca if x["ok"] and x["pegas"]]
    resto = [x for x in cerca if not x["ok"]]; pos = sorted((x for x in filas if x["tenida"]), key=lambda x: x["residual"]["tir"])
    L = [f"# Vigilancia de tesis ({C.now():%Y-%m-%d %H:%M})", "", f"{len(filas)} tesis recalculadas al precio de hoy: {len(libres)} fuera de cartera y {len(pos)} posiciones.", ""]
    L += ["## 🔔 En precio (sin contar comité, caja y hueco)", ""] + ([f"- **{x['nombre']} ({x['ticker']})** a {px(x['precio'], x)}: TIR {pct(x['tir'])} (umbral {x['umbral']:.0%}), {com(x)}" for x in buenas] or ["- Ninguna."])
    if malas: L += ["", "Cumplen la TIR pero **no se pueden comprar**:"] + [f"- {x['nombre']} ({x['ticker']}): TIR {pct(x['tir'])} · {'; '.join(x['pegas'])}" for x in malas]
    L += ["", f"## 👀 Cerca (entran si caen un {CERCA:.0%} o menos)", ""]
    if resto: L += ["| Valor | Precio | Entra con ≤ | Falta | TIR hoy | Comité | Pegas |", "|---|---|---|---|---|---|---|"] + [
        f"| {x['nombre']} ({x['ticker']}) | {px(x['precio'], x)} | {px(x['entrada'], x)} | {F.pct(x['entrada'] / x['precio'] - 1)} | {pct(x['tir'])} | {com(x).replace('comité del ', '')} | {'; '.join(x['pegas']) or '—'} |" for x in resto]
    else: L.append("Ninguna.")
    neg = [x for x in pos if x["residual"]["vender_sin_sustituta"]]; baj = [x for x in pos if x["residual"]["por_debajo"] and x not in neg]; amp = [x for x in pos if x["ok"]]
    lista = lambda xs: " · ".join(f"{x['ticker']} {pct(x['residual']['tir'])}" for x in xs) or "ninguna"
    L += ["", "## Posiciones", "", f"- 🔴 **TIR negativa** (vender, con comité reciente): {lista(neg)}", f"- 🟠 Por debajo del 5% (vender solo con sustituta): {lista(baj)}",
          f"- 🟢 Cumplen para ampliar (con comité nuevo): " + (" · ".join(f"{x['ticker']} {pct(x['tir'])} ({com(x)})" for x in amp) or "ninguna")]
    if errores: L += ["", "## ⚠️ Sin comprobar", ""] + [f"- {e}" for e in errores]
    txt = "\n".join(L) + "\n"; open(os.path.join(ROOT, "plan/vigilancia.md"), "w", encoding="utf-8").write(txt); print(txt)

if __name__ == "__main__":
    main()
