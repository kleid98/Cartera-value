#!/usr/bin/env python3
"""Pruebas del motor con datos fijos (sin red). Ejecutar tras cualquier cambio en scripts/:

    python3 scripts/test_motor.py

Comprueban costes, saltos de precio, validación de órdenes, lotes FIFO, control de caja, la calculadora de EV,
la reconciliación del comité y el registro de una compra de principio a fin. Si algo falla, no se sube el cambio.
"""
import contextlib, copy, io, os, shutil, sys, tempfile, unittest, warnings
warnings.simplefilter("ignore", ResourceWarning)
from datetime import date, datetime, timedelta
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import cartera as C, ev as E, comite_registrar as R

FX = {"EUR": 1.0, "GBP": 0.85, "USD": 1.10, "DKK": 7.46, "CAD": 1.50, "JPY": 160.0, "CHF": 0.95, "SEK": 11.0, "NOK": 11.5}

def op(i, tipo, **k):
    base = {"id": f"T-{i:04d}", "fecha_hora": f"2026-11-{15 + i:02d} 10:00:00", "tipo": tipo, "divisa": "EUR", "ticker": "",
            "importe_divisa": 0, "costes_total_divisa": 0, "importe_eur": 0, "cantidad": 0, "precio": 0, "provisional": "N",
            "nombre": "", "isin": "", "mercado": "PARIS", "pais_emisor": "FR", "sector": "Bancos", "unidad_precio": "EUR"}
    base.update(k); return base

EV = {"ticker": "PRU.PA", "mercado": "PARIS", "pais": "FR", "precio_actual": 100.0, "fecha": "2026-11-09",
      "escenarios": {"desastre": {"prob": 0.10, "precio_3a": 55, "dividendos_3a": 5},
                     "bajista": {"prob": 0.25, "precio_3a": 90, "dividendos_3a": 10},
                     "base": {"prob": 0.45, "precio_3a": 130, "dividendos_3a": 12},
                     "alcista": {"prob": 0.20, "precio_3a": 170, "dividendos_3a": 14}},
      "comite": {"valorador_ciego": {"tir": None, "prob_desastre": None}, "bajista": {"prob_desastre": None, "veto": False}}}

class Motor(unittest.TestCase):
    def setUp(self):
        C._FX = dict(FX)
        real = C.eventos_desde; self.addCleanup(setattr, C, "eventos_desde", real)
        C.eventos_desde = lambda ticker, dia: (0.0, 1.0)      # sin red: ni dividendos ni splits desde la tesis

    def test_costes(self):
        c = C.costes("COMPRA", "PARIS", 5, 100.0, "FR")       # 500 €: mínimo 1,25 + 1 pb + TTF 0,4%
        self.assertEqual((c["comision_ibkr"], c["tasas_terceros"], c["impuesto_transaccion"], c["total"]), (1.25, 0.05, 2.0, 3.3))
        c = C.costes("COMPRA", "MADRID", 100, 5.0, "ES")      # Fixed: mínimo 3 €, sin tasas, ITF 0,2%
        self.assertEqual((c["comision_ibkr"], c["tasas_terceros"], c["impuesto_transaccion"]), (3.0, 0.0, 1.0))
        c = C.costes("COMPRA", "LONDRES", 100, 500.0, "GB")   # 500p = 5 £: valor 500 £, stamp duty 0,5%
        self.assertEqual((c["valor"], c["comision_ibkr"], c["impuesto_transaccion"]), (500.0, 1.0, 2.5))
        c = C.costes("VENTA", "LONDRES", 100, 500.0, "GB")    # las ventas no pagan stamp duty
        self.assertEqual(c["impuesto_transaccion"], 0.0)
        c = C.costes("COMPRA", "TORONTO", 8, 87.0, "CA")      # 0,008 CAD/acción, mínimo 1 CAD
        self.assertEqual(c["comision_ibkr"], 1.0)
        c = C.costes("COMPRA", "XETRA", 2000, 50.0, "DE")     # 100.000 €: 0,05% = 50 → tope 29 €
        self.assertEqual(c["comision_ibkr"], 29.0)

    def test_fx(self):
        f = C.coste_fx_eur(425.0, "GBP")                      # 500 € de base: mínimo 2 USD y 0,03% de diferencial
        self.assertAlmostEqual(f["eur_base"], 500.0, places=6)
        self.assertAlmostEqual(f["comision_eur"], 2 / 1.10, places=6)
        self.assertAlmostEqual(f["diferencial_eur"], 0.15, places=6)
        self.assertAlmostEqual(C.eur_por("GBX"), 1 / 0.85 / 100, places=9)

    def test_tick(self):
        for precio, unidad, esperado in ((96.18, "GBX", 0.02), (151.5, "GBX", 0.05), (263.4, "GBX", 0.1), (587.8, "GBX", 0.2),
                                         (2973, "GBX", 1.0), (4.13, "EUR", 0.001), (9.62, "EUR", 0.002), (91.93, "EUR", 0.02),
                                         (87.38, "CAD", 0.01), (2500, "JPY", 1.0)):
            self.assertEqual(C.tick_size(precio, unidad), esperado, (precio, unidad))

    def test_cruce_estricto(self):
        t0 = datetime(2026, 11, 16, 9, 30, tzinfo=C.MAD); fin = t0 + timedelta(hours=8)
        velas = [(t0 - timedelta(minutes=5), 9.9, 10.0, 9.0),   # anterior a la orden: no cuenta
                 (t0 + timedelta(minutes=1), 10.1, 10.2, 10.0),  # toca el límite sin cruzarlo: no ejecuta
                 (t0 + timedelta(minutes=2), 10.0, 10.1, 9.99)]  # mínimo < límite: ejecuta al límite
        self.assertEqual(C.cruce("PASIVA", "COMPRA", 10.0, velas, t0, fin), (10.0, velas[2][0]))
        self.assertIsNone(C.cruce("PASIVA", "COMPRA", 10.0, velas[:2], t0, fin))
        self.assertIsNone(C.cruce("PASIVA", "VENTA", 10.2, velas, t0, fin))          # máximo = límite: no ejecuta
        self.assertEqual(C.cruce("PASIVA", "VENTA", 10.15, velas, t0, fin), (10.15, velas[1][0]))
        self.assertEqual(C.cruce("APERTURA", "COMPRA", 0, velas, t0, fin), (10.1, velas[1][0]))
        self.assertIsNone(C.cruce("PASIVA", "COMPRA", 10.0, velas, t0, t0 + timedelta(seconds=90)))  # tras el cierre no

    def test_fifo_y_caja(self):
        ops = [op(1, "APORTACION", importe_divisa=10000, importe_eur=10000),
               op(2, "COMPRA", ticker="AAA.PA", cantidad=10, precio=50, importe_divisa=500, costes_total_divisa=3, importe_eur=503),
               op(3, "COMPRA", ticker="AAA.PA", cantidad=10, precio=40, importe_divisa=400, costes_total_divisa=3, importe_eur=403),
               op(4, "VENTA", ticker="AAA.PA", cantidad=15, precio=60, importe_divisa=900, costes_total_divisa=2, importe_eur=898)]
        lotes, caja, info, realizado = C.derivar(ops)
        self.assertAlmostEqual(caja["EUR"], 10000 - 503 - 403 + 898)
        self.assertEqual(len(lotes["AAA.PA"]), 1)                       # el primer lote se cierra entero (FIFO)
        self.assertAlmostEqual(lotes["AAA.PA"][0]["cantidad"], 5)
        self.assertAlmostEqual(lotes["AAA.PA"][0]["coste_eur"], 201.5)
        self.assertAlmostEqual(realizado["AAA.PA"], 898 - 503 - 201.5)
        self.assertEqual(C.lotes_fifo_a_cerrar("AAA.PA", 15, ops[:3]), [("2026-11-17", 10, 10), ("2026-11-18", 5, 10)])

    def test_caja_libre(self):
        ops = [op(1, "APORTACION", importe_divisa=1000, importe_eur=1000)]
        pend = [{"estado": "PENDIENTE", "lado": "COMPRA", "mercado": "PARIS", "cantidad": "5", "limite": "100", "pais_emisor": "FR"},
                {"estado": "CADUCADA", "lado": "COMPRA", "mercado": "PARIS", "cantidad": "5", "limite": "100", "pais_emisor": "FR"}]
        self.assertAlmostEqual(C.caja_libre_eur(pend, ops), 1000 - 503.3)

    def test_financiar(self):
        """Fallo del 21/12/2026: el control sumaba todas las divisas y una compra en euros podía dejar los euros en negativo."""
        caja = {"EUR": 244.52, "GBP": 508.66, "CAD": 2.45}
        cambios, fin, faltan = C.financiar(caja, "EUR", 501.30)                      # faltan 256,78 € → se venden libras
        self.assertEqual(faltan, 0.0); self.assertEqual([c[0] for c in cambios], ["GBP"])
        self.assertTrue(0 <= fin["EUR"] < 0.05); self.assertAlmostEqual(-cambios[0][2], 256.78, delta=0.05)
        self.assertAlmostEqual(-cambios[0][1], (256.78 + 2 / 1.10) / (1 - 0.0003) * 0.85, delta=0.05)   # paga diferencial y comisión
        self.assertEqual(caja["EUR"], 244.52)                                        # no toca la caja de entrada
        cambios, fin, faltan = C.financiar(caja, "GBP", 503.55)                      # hay libras: ningún cambio
        self.assertEqual((cambios, faltan), ([], 0.0)); self.assertAlmostEqual(fin["GBP"], 5.11)
        cambios, fin, faltan = C.financiar({"EUR": 1000.0}, "GBP", 503.55)           # caso de siempre: euros → libras
        self.assertAlmostEqual(1000 - fin["EUR"], 503.55 / 0.85 * 1.0003 + 2 / 1.10, delta=0.01); self.assertEqual(faltan, 0.0)
        cambios, fin, faltan = C.financiar({"EUR": 10.0, "GBP": 400.0}, "CAD", 600.0)  # libras → euros → dólares canadienses
        self.assertEqual([c[0] for c in cambios], ["GBP", "CAD"]); self.assertEqual(faltan, 0.0)
        self.assertAlmostEqual(fin["CAD"], 0, places=6); self.assertGreaterEqual(fin["EUR"], -0.005)
        self.assertGreater(C.financiar(caja, "EUR", 1000)[2], 100)                   # no llega ni vendiéndolo todo
        self.assertGreater(C.financiar({"EUR": 100.0, "CAD": 2.45}, "EUR", 101.0)[2], 0.9)   # 2,45 CAD no pagan la comisión
        # el total parecía bastar, pero el coste del cambio no cabe: antes pasaba
        self.assertGreater(C.financiar({"EUR": 0.0, "GBP": 425.0}, "EUR", 499.0)[2], 0.5)
        # dos órdenes: la pendiente ya se ha comido las libras
        ops = [op(1, "APORTACION", importe_divisa=300, importe_eur=300), op(2, "APORTACION", divisa="GBP", importe_divisa=430, importe_eur=500)]
        pend = [{"estado": "PENDIENTE", "lado": "COMPRA", "mercado": "PARIS", "cantidad": "5", "limite": "100", "pais_emisor": "FR"}]
        self.assertGreater(C.financiar(C.caja_tras_pendientes(pend, ops), "EUR", 503.3)[2], 100)

    def test_ejecucion_en_euros_con_libras(self):
        tmp = tempfile.mkdtemp(); raiz = C.ROOT
        try:
            os.makedirs(os.path.join(tmp, "ledger")); C.ROOT = tmp
            for i, (d, v) in enumerate((("EUR", 244.52), ("GBP", 508.66)), 1):
                C.append_csv("ledger/operaciones.csv", C.OP_F, op(i, "APORTACION", divisa=d, importe_divisa=v, importe_eur=v))
            o = {"id": "O-1", "lado": "COMPRA", "ticker": "PRU.DE", "nombre": "P", "isin": "", "mercado": "XETRA", "pais_emisor": "DE",
                 "sector": "X", "cantidad": "5", "provisional": "N", "motivo": "prueba", "tesis": "tesis/no.md"}
            with contextlib.redirect_stderr(io.StringIO()):
                nuevas = C.registrar_ejecucion(o, 100.0, datetime(2026, 12, 22, 10, 0, tzinfo=C.MAD))
            self.assertEqual([n["tipo"] for n in nuevas], ["FX", "COMPRA"]); self.assertLess(nuevas[0]["importe_divisa"], 0)
            _, caja, _, _ = C.derivar()
            self.assertTrue(-0.005 <= caja.get("EUR", 0) < 0.05, caja); self.assertGreater(caja["GBP"], 280)
        finally:
            C.ROOT = raiz; shutil.rmtree(tmp)

    def test_splits(self):
        base = [op(1, "APORTACION", importe_divisa=2000, importe_eur=2000),
                op(2, "COMPRA", ticker="AAA.PA", cantidad=10, precio=50, importe_divisa=500, costes_total_divisa=3, importe_eur=503)]
        lotes, caja, _, real = C.derivar(base + [op(3, "SPLIT", ticker="AAA.PA", cantidad=4)])      # 4:1
        l = lotes["AAA.PA"][0]
        self.assertEqual((l["cantidad"], l["precio"], l["coste_eur"]), (40, 12.5, 503.0)); self.assertAlmostEqual(caja["EUR"], 1497)
        self.assertEqual(real, {}); self.assertEqual(C.factor_split("AAA.PA", "2026-11-17 10:00:00", base + [op(3, "SPLIT", ticker="AAA.PA", cantidad=4)]), 4)
        lotes, caja, _, real = C.derivar(base + [op(3, "SPLIT", ticker="AAA.PA", cantidad=0.25, importe_divisa=100, importe_eur=100)])  # 1:4
        l = lotes["AAA.PA"][0]                                                       # 2,5 acciones → 2 y media acción en efectivo (100 €)
        self.assertAlmostEqual(l["cantidad"], 2); self.assertAlmostEqual(l["coste_eur"], 503 * 0.8); self.assertAlmostEqual(caja["EUR"], 1597)
        self.assertAlmostEqual(real["AAA.PA"], 100 - 503 * 0.2)
        # lo comprado después del split no se multiplica, aunque en el libro vaya delante
        lotes, _, _, _ = C.derivar(base + [op(5, "COMPRA", ticker="AAA.PA", cantidad=30, precio=12.5, importe_divisa=375, importe_eur=375),
                                           op(4, "SPLIT", ticker="AAA.PA", cantidad=4)])
        self.assertEqual([x["cantidad"] for x in lotes["AAA.PA"]], [40, 30])
        # detección con una respuesta de Yahoo; una segunda pasada no lo repite y una escisión (1253:1000) no se registra
        ts = lambda d: datetime(2026, 12, d, 9, 0, tzinfo=C.MAD).timestamp()
        ch = {"meta": {}, "timestamp": [ts(9), ts(10)], "indicators": {"quote": [{"close": [12.0, 12.4]}]},
              "events": {"splits": {"1": {"date": ts(10), "numerator": 4.0, "denominator": 1.0}, "2": {"date": ts(11), "numerator": 1253.0, "denominator": 1000.0}}}}
        tmp = tempfile.mkdtemp(); raiz = C.ROOT
        try:
            os.makedirs(os.path.join(tmp, "ledger")); C.ROOT = tmp
            for o in base: C.append_csv("ledger/operaciones.csv", C.OP_F, o)
            avisos = C.registrar_splits({"AAA.PA": ch})
            self.assertTrue(any("10 → 40" in x for x in avisos)); self.assertTrue(any("escisión" in x for x in avisos))
            C.registrar_splits({"AAA.PA": ch}); ops = C.operaciones()
            self.assertEqual([o["tipo"] for o in ops], ["APORTACION", "COMPRA", "SPLIT"])
            self.assertEqual(C.derivar(ops)[0]["AAA.PA"][0]["cantidad"], 40)
        finally:
            C.ROOT = raiz; shutil.rmtree(tmp)

    def test_fx_caducado(self):
        t = lambda d, h: datetime(2026, 12, d, h, 5, tzinfo=C.MAD)
        self.assertFalse(C.fx_caducado({"_fecha": "2026-12-18"}, t(21, 9)))           # por la mañana aún no hay otro
        self.assertTrue(C.fx_caducado({"_fecha": "2026-12-18"}, t(21, 23)))           # en el cierre sí: hay que pedir el de hoy
        self.assertFalse(C.fx_caducado({"_fecha": "2026-12-21"}, t(21, 23)))
        self.assertFalse(C.fx_caducado({"_fecha": "2026-12-18"}, t(20, 18)))          # domingo

    def test_tamano_compra(self):
        # Regla del 14/12/2026: ~500 € mínimo (acciones enteras, desde el 90%), se puede comprar más; tope 15% por posición
        self.assertEqual(C.cantidad_compra(500, 24.30), (20, None))           # 486 €: a la baja, dentro del mínimo
        self.assertEqual(C.cantidad_compra(500, 300.0)[0], 2)                  # 1 acción = 300 € < 450 → se sube a 2
        self.assertEqual(C.cantidad_compra(500, 900.0)[0], 1)                  # sin tope de 750 € por acción
        self.assertEqual(C.cantidad_compra(1000, 24.30)[0], 41)               # sobreponderar: compra mayor
        self.assertEqual(C.cantidad_compra(500, 3.0, 100)[0], 200)            # Japón, lotes de 100: 300 € → 600 €
        self.assertIsNotNone(C.cantidad_compra(500, 24.30, cantidad=10)[1])   # 243 €: por debajo del mínimo
        ops = [op(1, "APORTACION", importe_divisa=10000, importe_eur=10000),
               op(2, "COMPRA", ticker="AAA.PA", cantidad=40, precio=25, importe_divisa=1000, importe_eur=1000),
               op(3, "FX", divisa="EUR", importe_divisa=0)]
        raiz, tmp = C.ROOT, tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(tmp, "ledger")); C.ROOT = tmp          # sin cartera.json: el resto se valora a coste
            peso, actual = C.peso_tras_compra("AAA.PA", 20, 25.0, 25.0, ops)
            self.assertAlmostEqual(actual, 1000)
            self.assertAlmostEqual(peso, 1500 / 10000, places=6)              # justo en el tope del 15%
        finally:
            C.ROOT = raiz; shutil.rmtree(tmp)

    def test_ev_propia(self):
        r = E.calcular(EV)
        coste = (3.3 + 1.3) / 500
        self.assertAlmostEqual(r["coste_ida_vuelta_pct"], round(coste, 4))
        self.assertAlmostEqual(r["retornos_3a"]["desastre"], round((55 + 5 * (1 - 0.128)) / 100 - 1 - coste, 4))
        er = sum(v["prob"] * ((v["precio_3a"] + v["dividendos_3a"] * 0.872) / 100 - 1 - coste) for v in EV["escenarios"].values())
        self.assertAlmostEqual(r["tir"], round((1 + er) ** (1 / 3) - 1, 4))
        self.assertTrue(r["cumple"]["desastre ≥ -50%"])
        self.assertLess(E.evaluar(EV, 110.0)["propio"]["tir"], r["tir"])            # más caro → menos TIR
        self.assertFalse(E.evaluar(EV, 125.0)["propio"]["cumple"]["desastre ≥ -50%"])  # y el desastre deja de cumplir
        po = E.evaluar(EV)["precio_objetivo"]                                       # objetivo = escenario base; esperado = media ponderada
        self.assertEqual(po["base_3a"], EV["escenarios"]["base"]["precio_3a"])
        self.assertAlmostEqual(po["esperado_3a"], sum(v["prob"] * v["precio_3a"] for v in EV["escenarios"].values()), places=2)
        self.assertAlmostEqual(E.evaluar(EV, 110.0)["precio_objetivo"]["potencial_base"], po["base_3a"] / 110 - 1, places=4)

    def test_horizonte_y_residual(self):
        """Fallo del 21/12/2026: la TIR repartía siempre entre 3 años y, para vender, descontaba una compra ya pagada."""
        ev = copy.deepcopy(EV); ev["comite"] = {"valorador_ciego": {"tir": 0.10, "prob_desastre": 0.10, "precio": 100.0}, "bajista": {"prob_desastre": 0.10, "veto": False}}
        d0 = date(2026, 11, 9); orig = copy.deepcopy(ev)
        hoy = E.evaluar(ev, 100.0, hoy=d0)                                          # el mismo día: igual que la tesis
        self.assertEqual(hoy["propio"]["tir"], E.evaluar(ev)["propio"]["tir"]); self.assertEqual(hoy["horizonte_anos"], 3.0)
        un = E.evaluar(ev, 100.0, hoy=date(2027, 11, 9)); er = un["propio"]["retorno_esperado_3a"]
        self.assertAlmostEqual(un["propio"]["tir"], (1 + er) ** (1 / 2) - 1, places=3)   # quedan 2 años
        self.assertGreater(un["comite"]["tir_valorador_neta"], hoy["comite"]["tir_valorador_neta"])
        self.assertEqual(E.evaluar(ev, 100.0, hoy=date(2030, 1, 1))["horizonte_anos"], 1.0)   # nunca menos de un año, y avisa
        self.assertIn("aviso", E.evaluar(ev, 100.0, hoy=date(2030, 1, 1)))
        # dividendos ya pagados: salen de los cuatro escenarios y del valorador
        pag = E.evaluar(ev, 100.0, pagados=4.0, hoy=d0)
        self.assertAlmostEqual(pag["propio"]["retorno_esperado_3a"], hoy["propio"]["retorno_esperado_3a"] - 0.04 * 0.872, places=3)
        self.assertLess(pag["comite"]["tir_valorador_neta"], hoy["comite"]["tir_valorador_neta"])
        # split 4:1 con el precio a la cuarta parte: nada cambia salvo el redondeo de costes
        sp = E.evaluar(ev, 25.0, factor=4.0, hoy=d0)
        self.assertAlmostEqual(sp["comite"]["tir_final"], hoy["comite"]["tir_final"], places=3); self.assertEqual(sp["precio_objetivo"]["base_3a"], 32.5)
        # residual: solo cuenta el coste de vender
        res = E.evaluar(ev, 100.0, hoy=d0, residual=True)
        self.assertAlmostEqual(res["propio"]["coste_ida_vuelta_pct"], 1.3 / 500, places=4); self.assertGreater(res["residual"]["tir"], hoy["comite"]["tir_final"])
        self.assertTrue(E.evaluar(ev, 140.0, hoy=d0, residual=True)["residual"]["por_debajo"])
        # 23/12/2026: comité repetido un año después de la tesis: sus 3 años cuentan desde su informe, no desde la tesis
        nuevo = copy.deepcopy(ev); nuevo["comite"]["valorador_ciego"].update(fecha="2027-11-09", dividendos_esperados_3a=11.0); h = date(2027, 11, 9)
        a, b = E.evaluar(ev, 100.0, hoy=h)["comite"], E.evaluar(nuevo, 100.0, hoy=h)["comite"]
        self.assertAlmostEqual(b["tir_valorador_neta"], hoy["comite"]["tir_valorador_neta"], places=2)
        self.assertLess(b["tir_valorador_neta"], a["tir_valorador_neta"]); self.assertEqual(a["tir_ajustada_propia"], b["tir_ajustada_propia"])
        self.assertEqual(b["fecha"], "2027-11-09")
        c = E.evaluar(nuevo, 100.0, hoy=h, pagados=4.0, desde_vc=(0.0, 1.0))["comite"]   # lo pagado antes del informe no se le resta
        self.assertEqual(c["tir_valorador_neta"], b["tir_valorador_neta"])
        # 22/12/2026: entre 0% y 5% hace falta sustituta; por debajo de 0% se vende sin ella
        flojo, malo = (E.evaluar(ev, p, hoy=d0, residual=True)["residual"] for p in (115.0, 140.0))
        self.assertTrue(0 < flojo["tir"] < 0.05); self.assertTrue(flojo["por_debajo"]); self.assertFalse(flojo["vender_sin_sustituta"])
        self.assertLess(malo["tir"], 0); self.assertTrue(malo["vender_sin_sustituta"])
        self.assertEqual(ev, orig)                                                  # la tesis no se modifica

    def test_reconciliacion(self):
        ev = copy.deepcopy(EV); propia = E.calcular(EV)
        ev["comite"] = {"valorador_ciego": {"tir": 0.10, "prob_desastre": 0.10, "precio": 100.0}, "bajista": {"prob_desastre": 0.10, "veto": False}}
        c = E.evaluar(ev)["comite"]
        self.assertAlmostEqual(c["prob_desastre_usada"], 0.10)
        self.assertLess(c["tir_valorador_neta"], 0.10)                              # se le restan costes y retención
        self.assertAlmostEqual(c["tir_final"], round((propia["tir"] + c["tir_valorador_neta"]) / 2, 4), places=3)
        ev["comite"]["valorador_ciego"]["tir"] = 0.01                               # diferencia ≥ 5 pp → la más baja + 2,5 pp
        c = E.evaluar(ev)["comite"]
        self.assertIn("tope", c["regla"])
        self.assertAlmostEqual(c["tir_final"], round(c["tir_valorador_neta"] + 0.025, 4), places=3)
        ev["comite"]["bajista"] = {"prob_desastre": 0.40, "veto": True}             # media de las tres y veto
        c = E.evaluar(ev)["comite"]
        self.assertAlmostEqual(c["prob_desastre_usada"], 0.20)
        self.assertFalse(c["compra_ok"]); self.assertFalse(c["cumple"]["sin veto del bajista"])
        self.assertAlmostEqual(sum(c["probs"].values()), 1.0, places=3)

    def test_valorador_exacto(self):
        ruta = os.path.join(ROOT, "plan/comite_informes/informe_valorador_TEP.PA.md")
        tir, div = R.tabla_valorador(open(ruta, encoding="utf-8").read())
        self.assertAlmostEqual(tir, 0.1279, places=3)                               # el informe redondeaba a 0.13
        self.assertAlmostEqual(div, 0.15 * 8 + 0.35 * 13.5 + 0.35 * 14 + 0.15 * 14.5, places=3)

    def test_compra_de_principio_a_fin(self):
        tmp = tempfile.mkdtemp(); raiz = C.ROOT
        try:
            os.makedirs(os.path.join(tmp, "ledger")); os.makedirs(os.path.join(tmp, "tesis"))
            shutil.copy(os.path.join(ROOT, "tesis/NWG.L.md"), os.path.join(tmp, "tesis/NWG.L.md"))
            C.ROOT = tmp
            C.append_csv("ledger/operaciones.csv", C.OP_F, {"id": "T-0001", "fecha_hora": "2026-11-07 12:00:00", "tipo": "APORTACION",
                         "divisa": "EUR", "importe_divisa": 10000, "importe_eur": 10000, "costes_total_divisa": 0})
            o = {"id": "O-0001", "lado": "COMPRA", "ticker": "NWG.L", "nombre": "NatWest Group", "isin": "GB00BM8PJY71", "mercado": "LONDRES",
                 "pais_emisor": "GB", "sector": "Bancos", "cantidad": "71", "provisional": "S", "motivo": "prueba", "tesis": "tesis/NWG.L.md"}
            nuevas = C.registrar_ejecucion(o, 587.4, datetime(2026, 11, 16, 10, 0, tzinfo=C.MAD))
            self.assertEqual([n["tipo"] for n in nuevas], ["FX", "COMPRA"])
            lotes, caja, _, _ = C.derivar()
            self.assertAlmostEqual(lotes["NWG.L"][0]["cantidad"], 71)
            self.assertLess(abs(caja.get("GBP", 0)), 0.02)                          # se convierte justo lo necesario
            valor = 71 * 5.874; costes = 1.0 + round(valor * 0.0001, 2) + round(valor * 0.005, 2)
            self.assertAlmostEqual(10000 - caja["EUR"], (valor + costes) / 0.85 * 1.0003 + 2 / 1.10, delta=0.05)
            pred = C.read_csv("ledger/predicciones.csv", C.PRED_F)
            self.assertEqual(len(pred), 1); self.assertEqual(pred[0]["ticker"], "NWG.L")
            self.assertTrue(pred[0]["tir_comite"] and pred[0]["pd_bajista"] and pred[0]["precio_3a_base"])
            # Ficha de entrada y de salida (por qué y precio objetivo), con el libro y la predicción recién creados
            import ficha as F
            ficha, linea = F.ficha_compra(os.path.join(tmp, "tesis/NWG.L.md"), 587.4)
            self.assertIn("Entrada · NatWest Group (NWG.L)", ficha); self.assertIn("Qué me haría vender", ficha)
            self.assertIn("748 p (+27,3% desde 587,4 p)", ficha); self.assertEqual(linea, "Objetivo 3 años 748 p (+27,3%)")
            compra = [n for n in nuevas if n["tipo"] == "COMPRA"][0]
            self.assertIn("Objetivo 3 años 748 p", C.porque_operacion(compra))
            salida = F.ficha_venta(os.path.join(tmp, "tesis/NWG.L.md"), "Peso > 10%: recorte", 646.14)
            self.assertIn("comprada a 587,4 p", salida); self.assertIn("+10,0% en precio", salida)
            self.assertIn("objetivo de 748 p a 3 años", salida); self.assertIn("Peso > 10%: recorte", salida)
            sin = os.path.join(tmp, "tesis/SIN.md")
            open(sin, "w").write(open(os.path.join(tmp, "tesis/NWG.L.md")).read().replace("## En pocas palabras", "## Otra cosa"))
            self.assertRaises(F.FaltaResumen, F.ficha_compra, sin, 587.4)            # sin resumen no hay compra
        finally:
            C.ROOT = raiz; shutil.rmtree(tmp)

class Vigilancia(unittest.TestCase):
    def test_precio_de_entrada_es_el_mas_alto_que_cumple(self):
        import vigilancia as V
        ev = {"ticker": "X.PA", "mercado": "PARIS", "pais": "FR", "precio_actual": 100, "fecha": C.now().strftime("%Y-%m-%d"), "escenarios": {
              k: {"prob": p, "precio_3a": x, "dividendos_3a": 0} for k, p, x in (("desastre", .15, 60), ("bajista", .25, 100), ("base", .4, 130), ("alcista", .2, 160))}}
        d = {"pagados": 0.0, "factor": 1.0}
        self.assertFalse(V.cumple(ev, 100, d)); e = V.precio_entrada(ev, 100, d)
        self.assertTrue(50 < e < 100); self.assertTrue(V.cumple(ev, e, d)); self.assertFalse(V.cumple(ev, e * 1.005, d))
        self.assertEqual(V.precio_entrada(ev, 70, d), 70)                             # ya cumple: el de hoy

    def test_filtro_duro_fallido_en_la_decision(self):
        import vigilancia as V
        t = lambda x: f"# X\n## Decisión\n{x}\n## Historial\nfalla el filtro\n"
        for x in ("NO COMPRAR: incumple el filtro duro de capitalización", "Falla el filtro de beneficio", "incumple literalmente el filtro duro"): self.assertTrue(V.falla_en_tesis(t(x)), x)
        for x in ("Cumple todos los filtros", "Falla las tres reglas. Los filtros, bien"): self.assertFalse(V.falla_en_tesis(t(x)), x)

class Estimacion(unittest.TestCase):
    F = {"ticker": "A.PA", "nombre": "A", "mercado": "PARIS", "pais": "FR", "sector": "Industria", "precio": "100", "lote_eur": "100", "filtros_ko": "", "error": ""}

    def test_elegir(self):
        import estimacion as S
        f = lambda **k: self.F | k
        filas = [f(ticker="T"), f(ticker="KO", filtros_ko="deuda"), f(ticker="B", sector="Bancos"), f(ticker="J", pais="JP", lote_eur="2000"),
                 f(ticker="E1"), f(ticker="E2", precio="80"), f(ticker="N1"), f(ticker="N2"), f(ticker="N3", sector="Salud")]
        hechas = [{"ticker": "E1", "fecha": "2026-12-01", "precio": "100"}, {"ticker": "E2", "fecha": "2026-12-01", "precio": "100"}]
        el = S.elegir(filas, hechas, {"T"}, lambda t, s: s == "Bancos", 1500, 10, date(2026, 12, 27))
        self.assertEqual([x["ticker"] for x in el], ["E2", "N1", "N3"])                # E2 cayó un 20%; N2 sería la 3.ª de Industria
        self.assertIn("E1", [x["ticker"] for x in S.elegir(filas, hechas, {"T"}, lambda t, s: False, 1500, 10, date(2027, 6, 30))])

    def test_evaluar_y_ordenar(self):
        import estimacion as S
        esc = {k: {"prob": p, "precio_3a": x, "dividendos_3a": 5} for k, p, x in (("desastre", .15, 55), ("bajista", .25, 95), ("base", .4, 140), ("alcista", .2, 170))}
        a = S.evaluar({"ticker": "A.PA", "filtros": "OK", "escenarios": esc}, self.F)
        self.assertAlmostEqual(a["desastre"], -0.40, delta=0.02); self.assertEqual(a["umbral"], 0.10)
        b = a | {"ticker": "B.L", "tir": a["tir"] + 0.01, "umbral": 0.12}; c = S.evaluar({"ticker": "A.PA", "filtros": "FALLA"}, self.F)
        self.assertEqual([x["ticker"] for x in S.mejores([b, c, a])], ["A.PA", "B.L"])  # manda la distancia al umbral
        for malo in ({"base": esc["base"] | {"prob": .9}}, {"base": esc["base"] | {"precio_3a": 1.4}}):
            self.assertRaises(ValueError, S.evaluar, {"ticker": "A.PA", "filtros": "OK", "escenarios": esc | malo}, self.F)

if __name__ == "__main__":
    unittest.main(verbosity=1)
