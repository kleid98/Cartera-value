#!/usr/bin/env python3
"""Calculadora de EV y comprobación de reglas de compra.

Lee el bloque ```ev ... ``` (JSON) de una tesis (tesis/<TICKER>.md) o un JSON suelto y calcula:
  - retorno esperado a 3 años (incluye dividendos netos acumulados y costes de entrada/salida)
  - TIR anual esperada
  - asimetría (ganancia ponderada / pérdida ponderada)
  - si cumple las reglas de compra (config/reglas.json)
  - si la tesis tiene comité: reconciliación con los otros dos análisis

Uso: python3 scripts/ev.py tesis/X.md [--precio P | --precio-hoy] [--residual] [--ciego]
  --precio P     recalcula con otro precio de partida (escenarios y probabilidades no se tocan)
  --precio-hoy   igual, con el último precio de Yahoo (obligatorio justo antes de lanzar una orden)
  --residual     TIR de lo que ya se tiene (para decidir ventas): no descuenta el coste de la compra, que ya está pagado
  --ciego        solo retornos y TIR, sin umbrales ni veredicto (para el agente analista)

Horizonte (acordado con Ale el 21/12/2026): los escenarios son precios a 3 años DESDE la "fecha" del bloque ev. Sin precio,
se calcula en esa fecha (3 años). Con --precio o --precio-hoy se calcula HOY: quedan 3 años menos lo transcurrido, se quitan
los dividendos ya pagados y, si ha habido un split, los precios de la tesis se pasan a acciones de ahora. Por eso la "fecha"
solo se cambia cuando se reescriben los escenarios, nunca por un retoque de texto.

Formato del bloque ev:
{
  "ticker": "ULVR.L", "mercado": "LONDRES", "pais": "GB",
  "precio_actual": 4930,              # en unidad de cotización (GBX en Londres)
  "fecha": "2026-11-07",
  "escenarios": {
     "desastre": {"prob": 0.10, "precio_3a": 3000, "dividendos_3a": 450, "relato": "..."},
     "bajista":  {"prob": 0.25, "precio_3a": 4300, "dividendos_3a": 480, "relato": "..."},
     "base":     {"prob": 0.45, "precio_3a": 6000, "dividendos_3a": 500, "relato": "..."},
     "alcista":  {"prob": 0.20, "precio_3a": 7200, "dividendos_3a": 520, "relato": "..."}
  },
  "comite": {                          # opcional, se rellena tras el comité
     "valorador_ciego": {"tir": 0.112, "prob_desastre": 0.15, "precio": 4930, "dividendos_esperados_3a": 480,
                         "fecha": "2026-11-07"},   # día del informe: sus 3 años cuentan desde aquí (si falta, desde la tesis)
                                       # tir BRUTA y exacta (3 decimales) al precio que vio el valorador
     "bajista": {"prob_desastre": 0.20, "veto": false}
  }
}
Los dividendos se introducen BRUTOS por acción; se aplica la retención en origen del país.
"""
import json, os, re, sys
from datetime import date
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import cartera as C

def extraer(path):
    txt = open(path, encoding="utf-8").read()
    m = re.search(r"```ev\s*\n(.*?)\n```", txt, re.S)
    if not m: sys.exit("No hay bloque ```ev``` en " + path)
    return json.loads(re.sub(r"\s#.*", "", m.group(1)))

HORIZONTE_MIN = 1.0  # con menos de un año por delante la TIR anual se dispara sin significar nada: toca reescribir la tesis

def anos_restantes(ev, hoy=None):
    """Años que quedan hasta la fecha de los escenarios (3 años desde la fecha de la tesis)."""
    n = C.REGLAS["ev"]["horizonte_anos"]
    if not ev.get("fecha"): return float(n)
    pasados = ((hoy or C.now().date()) - date.fromisoformat(ev["fecha"])).days / 365.25
    return min(float(n), n - pasados)

def ajustar(ev, precio, pagados=0.0, factor=1.0, hoy=None, residual=False, factor_vc=None):
    """Tesis puesta al día: precio de hoy, años que quedan, sin los dividendos ya pagados (pagados: por acción de ahora) y
    con los precios en acciones de ahora (factor de split). Escenarios y probabilidades no se tocan."""
    ev = dict(ev, precio_actual=float(precio), _precio_tesis=float(ev["precio_actual"]) / factor, _residual=residual,
              _pagados=pagados, _anos=max(HORIZONTE_MIN, anos_restantes(ev, hoy)))
    ev["escenarios"] = {k: dict(v, precio_3a=v["precio_3a"] / factor if factor != 1 else v["precio_3a"],
                                dividendos_3a=max(0.0, v.get("dividendos_3a", 0) / factor - pagados))
                        for k, v in ev["escenarios"].items()}
    vc = (ev.get("comite") or {}).get("valorador_ciego")
    factor_vc = factor if factor_vc is None else factor_vc  # splits desde el informe del valorador, que puede ser posterior
    if vc and factor_vc != 1:
        vc = dict(vc, **{k: vc[k] / factor_vc for k in ("precio", "dividendos_esperados_3a") if vc.get(k) is not None})
        ev["comite"] = dict(ev["comite"], valorador_ciego=vc)
    return ev

def calcular(ev, prob_desastre_override=None):
    R = C.REGLAS["ev"]; mk = ev["mercado"]; m = C.MERCADOS[mk]
    fuera_euro = m["divisa"] != "EUR"
    p0 = float(ev["precio_actual"]); ret_div = C.FISC["retencion_dividendos"].get(ev["pais"], 0.0)
    # costes de ida y vuelta aproximados sobre una orden de ~500 €
    q = max(1, int(500 / (p0 * C.eur_por(m["unidad_precio"])))) if m.get("lote_minimo", 1) == 1 else m["lote_minimo"]
    ce = C.costes("COMPRA", mk, q, p0, ev["pais"]); cs = C.costes("VENTA", mk, q, p0, ev["pais"])
    residual = ev.get("_residual", False)  # lo que ya se tiene: el coste de compra está pagado y no cuenta para decidir
    coste_pct = ((0 if residual else ce["total"]) + cs["total"]) / ce["valor"]
    if fuera_euro:
        fx = C.coste_fx_eur(ce["valor"], m["divisa"]); coste_pct += (1 if residual else 2) * (fx["comision_eur"] + fx["diferencial_eur"]) / fx["eur_base"]
    esc = {k: dict(v) for k, v in ev["escenarios"].items()}
    if prob_desastre_override is not None and abs(prob_desastre_override - esc["desastre"]["prob"]) > 1e-9:
        extra = prob_desastre_override - esc["desastre"]["prob"]  # puede ser negativo (media < propia)
        esc["desastre"]["prob"] = prob_desastre_override
        # la diferencia se resta (o se suma) proporcionalmente a los escenarios favorables
        fav = esc["base"]["prob"] + esc["alcista"]["prob"]
        for k in ("base", "alcista"): esc[k]["prob"] -= extra * esc[k]["prob"] / fav
    tot = sum(v["prob"] for v in esc.values())
    if abs(tot - 1) > 0.001: sys.exit(f"Las probabilidades suman {tot}, no 1")
    rets = {}
    for k, v in esc.items():
        rets[k] = (v["precio_3a"] + v.get("dividendos_3a", 0) * (1 - ret_div)) / p0 - 1 - coste_pct
    er = sum(esc[k]["prob"] * rets[k] for k in esc)
    tir = (1 + er) ** (1 / ev.get("_anos", R["horizonte_anos"])) - 1 if er > -1 else -1
    gan = sum(esc[k]["prob"] * rets[k] for k in esc if rets[k] > 0)
    per = -sum(esc[k]["prob"] * rets[k] for k in esc if rets[k] < 0)
    asim = gan / per if per > 0 else float("inf")
    umbral = R["tir_min_fuera_euro"] if fuera_euro else R["tir_min_zona_euro"]
    checks = {
        f"TIR ≥ {umbral:.0%}": tir >= umbral,
        f"desastre ≥ {R['desastre_min_retorno']:.0%}": rets["desastre"] >= R["desastre_min_retorno"],
        f"asimetría ≥ {R['asimetria_min']}": asim >= R["asimetria_min"],
    }
    div_esp = sum(esc[k]["prob"] * esc[k].get("dividendos_3a", 0) for k in esc)  # bruto, en unidad de cotización
    return {"retornos_3a": {k: round(v, 4) for k, v in rets.items()}, "probs": {k: round(v["prob"], 4) for k, v in esc.items()},
            "retorno_esperado_3a": round(er, 4), "tir": round(tir, 4), "asimetria": round(asim, 2) if asim != float("inf") else "inf",
            "coste_ida_vuelta_pct": round(coste_pct, 4), "umbral_tir": umbral, "cumple": checks, "compra_ok": all(checks.values()),
            "_div_esperado_bruto": div_esp, "_retencion_div": ret_div}

def tir_neta_valorador(vc, ajust, precio, precio_tesis, pagados=0.0, anos=None):
    """TIR del valorador ciego puesta en las mismas condiciones que la propia (regla del 09/11/2026):
    1) se recalcula al precio de hoy (el valorador la dio BRUTA a su precio: valor final = precio_vc × (1+TIR)^3);
    2) se restan los costes de ida y vuelta y la retención en origen de los dividendos;
    3) se quitan los dividendos ya pagados y se reparte entre los años que quedan, igual que la propia (21/12/2026),
       contando desde el día del informe del valorador, que puede ser posterior a la tesis (23/12/2026).
    Si el informe no trae los dividendos esperados, se usan los de la tesis propia como aproximación."""
    n = C.REGLAS["ev"]["horizonte_anos"]
    p_vc = float(vc.get("precio") or precio_tesis)
    valor_final = p_vc * (1 + vc["tir"]) ** n
    div = vc.get("dividendos_esperados_3a")
    div = ajust["_div_esperado_bruto"] if div is None else max(0.0, div - pagados)
    r = (valor_final - pagados) / precio - 1 - ajust["coste_ida_vuelta_pct"] - ajust["_retencion_div"] * div / precio
    return (1 + r) ** (1 / (anos or n)) - 1 if r > -1 else -1

def limpio(d): return {k: v for k, v in d.items() if not k.startswith("_")}

def precio_objetivo(ev, probs, p0):
    """Precio objetivo a 3 años (pedido por Ale el 10/11/2026). No es una regla nueva: son los precios de los escenarios
    de la tesis, sin tocar. base_3a = precio del escenario central (el "objetivo"); esperado_3a = media ponderada de los
    cuatro escenarios con las probabilidades que se usan para la TIR (las del comité si lo hay)."""
    esc = ev["escenarios"]; base = float(esc["base"]["precio_3a"])
    esp = sum(probs[k] * esc[k]["precio_3a"] for k in esc)
    div = sum(probs[k] * esc[k].get("dividendos_3a", 0) for k in esc)
    return {"unidad": C.MERCADOS[ev["mercado"]]["unidad_precio"], "base_3a": base, "potencial_base": round(base / p0 - 1, 4),
            "esperado_3a": round(esp, 2), "potencial_esperado": round(esp / p0 - 1, 4), "dividendos_esperados_3a": round(div, 2),
            "rango_3a": [esc["desastre"]["precio_3a"], esc["alcista"]["precio_3a"]]}

def evaluar_hoy(ev, precio, residual=False):
    """evaluar() a día de hoy, con los dividendos pagados y los splits que haya habido desde la fecha de la tesis (Yahoo)."""
    pagados, factor = C.eventos_desde(ev["ticker"], ev["fecha"]) if ev.get("fecha") else (0.0, 1.0)
    f_vc = fecha_valorador(ev)
    desde_vc = C.eventos_desde(ev["ticker"], f_vc) if f_vc and f_vc != ev.get("fecha") else (pagados, factor)
    return evaluar(ev, precio, pagados=pagados, factor=factor, residual=residual, desde_vc=desde_vc)

def fecha_valorador(ev):
    """Día del informe del valorador. Si el comité se repite sin reescribir los escenarios, es posterior a la tesis."""
    return ((ev.get("comite") or {}).get("valorador_ciego") or {}).get("fecha") or ev.get("fecha")

def evaluar(ev, precio=None, pagados=0.0, factor=1.0, hoy=None, residual=False, desde_vc=None):
    """Evaluación completa de una tesis. Sin precio: tal como se escribió, a 3 años. Con precio: a día de hoy (ver ajustar);
    para que cuente también los dividendos pagados y los splits, usa evaluar_hoy.
    desde_vc: (dividendos pagados, factor de split) desde el informe del valorador, si es de otro día que la tesis."""
    pagados_vc, factor_vc = desde_vc or (pagados, factor)
    anos_vc = max(HORIZONTE_MIN, anos_restantes({"fecha": fecha_valorador(ev)}, hoy)) if precio is not None else None
    ev = ajustar(ev, precio, pagados, factor, hoy, residual, factor_vc) if precio is not None else dict(ev)
    precio_tesis = float(ev.get("_precio_tesis", ev["precio_actual"]))
    p0 = float(ev["precio_actual"])
    propio = calcular(ev)
    out = {"ticker": ev["ticker"], "precio_usado": p0, "precio_tesis": precio_tesis,
           "horizonte_anos": round(ev.get("_anos", C.REGLAS["ev"]["horizonte_anos"]), 2), "propio": limpio(propio)}
    if precio is not None and anos_restantes(ev, hoy) < HORIZONTE_MIN:
        out["aviso"] = "A la tesis le queda menos de un año: reescribe los escenarios antes de decidir con esta TIR."
    if pagados: out["dividendos_ya_pagados"] = round(pagados, 4)
    if factor != 1: out["factor_split"] = factor
    com = ev.get("comite") or {}
    vc = com.get("valorador_ciego") or {}; bj = com.get("bajista") or {}
    if vc.get("tir") is not None or vc.get("prob_desastre") is not None or bj.get("prob_desastre") is not None:
        RC = C.REGLAS["comite"]
        pds = [ev["escenarios"]["desastre"]["prob"]] + [x for x in (vc.get("prob_desastre"), bj.get("prob_desastre")) if x is not None]
        # Regla acordada con Ale el 09/11/2026: media de las tres (antes: la más alta)
        pd = round(sum(pds) / len(pds), 4) if RC.get("prob_desastre_modo", "max") == "media" else max(pds)
        ajust = calcular(ev, pd)
        tir_vc = vc.get("tir"); tir_vc_neta = None
        if tir_vc is None: tir_final = ajust["tir"]; regla = "sin valorador ciego"
        else:
            tir_vc_neta = tir_neta_valorador(vc, ajust, p0, precio_tesis, pagados_vc, anos_vc) if RC.get("tir_valorador_neta", False) else tir_vc
            baja, media = min(ajust["tir"], tir_vc_neta), (ajust["tir"] + tir_vc_neta) / 2
            tope = RC.get("tope_sobre_la_mas_baja_pp")
            if abs(ajust["tir"] - tir_vc_neta) < 0.05: tir_final = media; regla = "diferencia < 5 pp → media"
            elif tope is not None: tir_final = baja + tope / 100; regla = f"diferencia ≥ 5 pp → la más baja + {tope} pp (tope)"
            else: tir_final = baja; regla = "diferencia ≥ 5 pp → la más baja (salvo error documentado)"
            if com.get("error_documentado_valorador") and tir_vc_neta < ajust["tir"]:
                tir_final = ajust["tir"]; regla += " — se usa la propia por error documentado en el valorador"
        veto = bool(bj.get("veto"))
        umbral = ajust["umbral_tir"]
        checks = dict(ajust["cumple"]); checks[f"TIR comité ≥ {umbral:.0%}"] = tir_final >= umbral
        checks["sin veto del bajista"] = not veto
        out["comite"] = {"fecha": fecha_valorador(ev), "prob_desastre_usada": pd, "tir_ajustada_propia": ajust["tir"], "tir_valorador_ciego": tir_vc,
                         "tir_valorador_neta": round(tir_vc_neta, 4) if tir_vc_neta is not None else None,
                         "tir_final": round(tir_final, 4), "regla": regla, "cumple": checks, "compra_ok": all(checks.values()),
                         "asimetria": ajust["asimetria"], "retornos_3a": ajust["retornos_3a"], "probs": ajust["probs"]}
    out["escenarios"] = {k: {x: round(v.get(x, 0), 4) for x in ("precio_3a", "dividendos_3a")} for k, v in ev["escenarios"].items()}
    if residual:
        t = out["comite"]["tir_final"] if "comite" in out else propio["tir"]; minimo = C.REGLAS["venta"]["tir_residual_min"]
        out["residual"] = {"tir": t, "minimo": minimo, "por_debajo": t < minimo,
                           "vender_sin_sustituta": t < C.REGLAS["venta"]["tir_residual_vender_sin_sustituta_por_debajo_de"],
                           "nota": "Por debajo del mínimo solo se vende si hay sustituta que cumpla las reglas de compra (21/12/2026); eso no se "
                                   "aplica a las provisionales en sus primeras 8 semanas. Si es negativa se vende siempre, sin sustituta (22/12/2026). "
                                   "En los dos casos, antes hace falta comité de hace 30 días o menos (ver comite.fecha; 23/12/2026). "
                                   "Los umbrales de «cumple» son los de compra: aquí no cuentan."}
    out["precio_objetivo"] = precio_objetivo(ev, (out.get("comite") or out["propio"])["probs"], p0)
    return out

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]; flags = [a for a in sys.argv[1:] if a.startswith("--")]
    if not args: sys.exit(__doc__)
    path = args[0]
    ev = extraer(path) if path.endswith(".md") else json.load(open(path))
    precio = None
    if "--precio-hoy" in flags: precio = C.cotizacion(ev["ticker"])["precio"]
    elif "--precio" in flags: precio = float(args[1])
    residual = "--residual" in flags
    if residual and precio is None: sys.exit("--residual necesita --precio-hoy o --precio P")
    out = evaluar(ev) if precio is None else evaluar_hoy(ev, precio, residual)
    if "--ciego" in flags:
        pr = out["propio"]
        out = {"ticker": out["ticker"], "retornos_3a": pr["retornos_3a"], "probs": pr["probs"],
               "retorno_esperado_3a": pr["retorno_esperado_3a"], "tir": pr["tir"], "asimetria": pr["asimetria"],
               "coste_ida_vuelta_pct": pr["coste_ida_vuelta_pct"]}
    print(json.dumps(out, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
