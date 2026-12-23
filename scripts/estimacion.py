#!/usr/bin/env python3
"""Búsqueda ampliada del DOMINGO (acordada con Ale el 23/12/2026): estimación rápida de ~10 empresas y tesis completa solo para 3.

  python3 scripts/estimacion.py elegir <dir_temporal> [--n 10]    después de cribado.py: elige las siguientes del cribado y escribe
                                                                  2 prompts (estimador_1.txt y estimador_2.txt)
  python3 scripts/estimacion.py registrar <dir_temporal>          lee estimacion_1.json y estimacion_2.json, calcula la TIR y las
                                                                  guarda en plan/estimaciones.csv; imprime las 3 mejores

Elige por puntuación, saltando las que ya tienen tesis, las financieras mientras el grupo esté lleno, los lotes japoneses que no
caben en el 15% por posición y las ya estimadas (salvo que hayan pasado 6 meses o hayan caído ≥ 15% desde entonces). Máximo 2 por
sector y domingo: el 23/12 la mitad de la tanda eran petroleras.
Una estimación solo sirve para ordenar: nunca permite comprar (hace falta tesis y comité) ni se copia en la tesis, que el analista
escribe de cero. La TIR se calcula con ev.py, con los mismos costes e impuestos que las tesis.
"""
import csv, json, os, sys
from datetime import date
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import cartera as C
import ev as E

CSV = "plan/estimaciones.csv"
CAMPOS = ["fecha", "ticker", "nombre", "mercado", "pais", "sector", "precio", "tir", "umbral", "desastre", "asimetria", "filtros",
          "nota_filtros", "por_que_barata", "riesgo", "escenarios"]
REPETIR_DIAS, REPETIR_CAIDA, TESIS_POR_DOMINGO, MAX_SECTOR = 180, 0.15, 3, 2

def ya_estimada(t, precio, hechas, hoy):
    h = [x for x in hechas if x["ticker"] == t]
    if not h: return False
    u = h[-1]; dias = (hoy - date.fromisoformat(u["fecha"])).days
    return dias < REPETIR_DIAS and precio > float(u["precio"]) * (1 - REPETIR_CAIDA)

def elegir(filas, hechas, con_tesis, saturado, tope_eur, n, hoy):
    out = []
    for f in filas:
        if f["filtros_ko"] or f["error"] or f["ticker"] in con_tesis or not f["precio"]: continue
        if ya_estimada(f["ticker"], float(f["precio"]), hechas, hoy) or saturado(f["ticker"], f["sector"]): continue
        if f["pais"] == "JP" and float(f["lote_eur"] or 0) > tope_eur: continue
        if sum(x["sector"] == f["sector"] for x in out) >= MAX_SECTOR: continue
        out.append(f)
        if len(out) == n: break
    return out

def evaluar(e, f):
    """Fila del CSV a partir de la respuesta del estimador (e) y los datos del cribado (f)."""
    fila = {k: f.get(k, "") for k in ("ticker", "nombre", "mercado", "pais", "sector", "precio")}
    fila |= {"fecha": C.now().strftime("%Y-%m-%d"), "filtros": e["filtros"], **{k: e.get(k, "") for k in ("nota_filtros", "por_que_barata", "riesgo")}}
    esc = e.get("escenarios")
    if e["filtros"] not in ("OK", "DUDA", "FALLA"): raise ValueError(f"filtros = {e['filtros']}")
    if e["filtros"] == "FALLA" and not esc: return fila
    if set(esc) != {"desastre", "bajista", "base", "alcista"}: raise ValueError("faltan escenarios")
    if abs(sum(x["prob"] for x in esc.values()) - 1) > 0.005: raise ValueError("las probabilidades no suman 1")
    orden = [esc[k]["precio_3a"] for k in ("desastre", "bajista", "base", "alcista")]
    if orden != sorted(orden) or not 0.1 < esc["base"]["precio_3a"] / float(f["precio"]) < 5: raise ValueError(f"precios raros ({orden}); ¿unidad equivocada?")
    p = E.evaluar({"ticker": f["ticker"], "mercado": f["mercado"], "pais": f["pais"], "precio_actual": float(f["precio"]), "escenarios": esc})["propio"]
    return fila | {"tir": p["tir"], "umbral": p["umbral_tir"], "desastre": p["retornos_3a"]["desastre"], "asimetria": p["asimetria"],
                   "escenarios": json.dumps({k: [v["prob"], v["precio_3a"], v["dividendos_3a"]] for k, v in esc.items()})}

def mejores(filas):
    """Las que pasan los filtros, por TIR estimada sobre su umbral (10% euro, 12% fuera)."""
    ok = [x for x in filas if x["filtros"] != "FALLA" and x.get("tir") not in ("", None)]
    return sorted(ok, key=lambda x: -(float(x["tir"]) - float(x["umbral"])))

def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("elegir", "registrar"): sys.exit(__doc__)
    d = os.path.abspath(sys.argv[2]); hechas = C.read_csv(CSV, CAMPOS)
    filas = list(csv.DictReader(open(C.P("plan/cribado.csv"), encoding="utf-8")))
    if sys.argv[1] == "elegir":
        n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 10
        valor = json.load(open(C.P("ledger/cartera.json")))["valor_total_eur"]
        con_tesis = {x[:-3] for x in os.listdir(C.P("tesis")) if x.endswith(".md")}
        el = elegir(filas, hechas, con_tesis, C.grupo_saturado, valor * C.REGLAS["peso_max_posicion"], n, C.now().date())
        if not el: sys.exit("No queda ninguna empresa del cribado por estimar.")
        os.makedirs(d, exist_ok=True); base = open(C.P("comite/estimacion.md"), encoding="utf-8").read().split("---", 1)[1].strip()
        dato = lambda f, k, et: f"{et} {f[k]}" if f[k] else None
        for i in (1, 2):
            grupo = el[i - 1::2]
            for viejo in (f"estimador_{i}.txt", f"estimacion_{i}.json"):
                if os.path.exists(os.path.join(d, viejo)): os.remove(os.path.join(d, viejo))
            if not grupo: continue
            lista = "\n".join(f"- {f['nombre']} ({f['ticker']}, {f['mercado']}, {f['pais']}, {f['sector']}): precio {f['precio']} {C.MERCADOS[f['mercado']]['unidad_precio']} · " + " · ".join(
                x for x in (dato(f, "cap_eur_bn", "cap. bn€"), dato(f, "per_fwd", "PER previsto"), dato(f, "ev_ebitda", "EV/EBITDA"),
                            dato(f, "fcf_yield", "FCF/cap."), dato(f, "dn_ebitda", "DN/EBITDA"), dato(f, "caida_52s", "vs. máximo 52s")) if x) for f in grupo)
            txt = base.replace("{FECHA}", C.now().strftime("%d/%m/%Y")).replace("{EMPRESAS}", lista).replace("{SALIDA}", os.path.join(d, f"estimacion_{i}.json"))
            open(os.path.join(d, f"estimador_{i}.txt"), "w", encoding="utf-8").write(txt)
        print(f"{len(el)} elegidas:", ", ".join(f"{f['nombre']} ({f['ticker']})" for f in el)); return
    por_t = {f["ticker"]: f for f in filas}; nuevas, malas = [], []; hoy = C.now().strftime("%Y-%m-%d")
    for i in (1, 2):
        p = os.path.join(d, f"estimacion_{i}.json")
        if not os.path.exists(p):
            if os.path.exists(os.path.join(d, f"estimador_{i}.txt")): malas.append(f"falta {p}")
            continue
        for e in json.load(open(p, encoding="utf-8")):
            t = e.get("ticker", "?")
            if any(x["ticker"] == t and x["fecha"] == hoy for x in hechas + nuevas): continue  # repetir `registrar` no duplica
            try: nuevas.append(evaluar(e, por_t[t]))
            except (KeyError, ValueError, TypeError) as x: malas.append(f"{t}: {x}")
    for x in nuevas: C.append_csv(CSV, CAMPOS, x)
    delta = mejores([x for x in hechas if x["fecha"] == hoy] + nuevas)
    print("| | Empresa | TIR estimada | Umbral | Desastre | Filtros | Por qué está barata |\n|---|---|---|---|---|---|---|")
    for i, x in enumerate(delta):
        print(f"| {'📝 tesis' if i < TESIS_POR_DOMINGO else ''} | {x['nombre']} ({x['ticker']}) | {float(x['tir']):.1%} | {float(x['umbral']):.0%} | {float(x['desastre']):.0%} | {x['filtros']} {x['nota_filtros']} | {x['por_que_barata']} |")
    for x in nuevas:
        if x["filtros"] == "FALLA": print(f"- ❌ {x['nombre']} ({x['ticker']}): {x['nota_filtros']}")
    for m in malas: print("- ⚠️ sin registrar:", m)

if __name__ == "__main__":
    main()
