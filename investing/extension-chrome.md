# Pasar operaciones a Investing con Claude en Chrome

Ale pasa las operaciones a Investing con la extensión **Claude en Chrome** (desde el 14/11/2026). Desde aquí no se
puede: la sesión no controla su navegador. El gestor prepara un mensaje con las operaciones de `pendiente.md`, Ale lo
pega en una conversación con la extensión y, cuando dice «pasadas», se marcan con `cartera.py investing-marcar`.

## Símbolos de Investing que no coinciden con el ticker oficial

| Valor | Ticker (Yahoo) | Investing | Cuidado con |
|---|---|---|---|
| Sanofi | SAN.PA | **SASY** (París, EUR, pair 414) | "SAN" es el DRC de CBOE Canadá; "AVEPp" es una línea secundaria |
| Azimut | AZM.MI | **AZMT** (Milán, pair 13378) | — |
| Magna | MG.TO | **MG** (Toronto, CAD, pair 24586) | MGA es Nueva York (USD) |
| BNP Paribas | BNP.PA | **BNPP** (París, pair 396) | — |
| Novo Nordisk | NOVO-B.CO | **NOVOb** (Copenhague, DKK, pair 555) | — |
| Bouygues | EN.PA | **BOUY** (París, pair 397) | — |
| freenet | FNTN.DE | **FNTGn** (Xetra, pair 6285) | — |
| Teleperformance | TEP.PA | **TEPRF** (París, pair 7087) | — |
| SCOR | SCR.PA | **SCOR** (París, pair 7007) | — |
| Mapfre, Linamar, Imperial, Ahold | MAP.MC, LNR.TO, IMB.L, AD.AS | MAP (466), LNR (Toronto CAD, 24576), IMB (Londres GBp, 6569), AD (Ámsterdam, 6909) | IMB: precio en peniques (2873) |
| Edenred | EDEN.PA | EDEN (París, EUR, pair 13146) | — |
| NN Group | NN.AS | NN (Ámsterdam, pair 943213) | — |
| Ayvens | AYV.PA | AYV (París, pair 1012045) | — |
| Intesa Sanpaolo | ISP.MI | ISP (Milán, pair 6951) | — |
| NatWest, BP, Harbour, Centrica | NWG.L, BP.L, HBR.L, CNA.L | NWG (295), BP (284), HBR (6718), CNA (6574) (Londres, GBp) | precio en peniques |

Añadir aquí cada valor nuevo que la extensión encuentre con otro símbolo.

## Cómo es el formulario «Añadir posición»
- Se busca en la caja "EUR/USD o BBVA" y se elige la fila de la bolsa ("Acción - París", etc.).
- Una vez elegido solo se ve el símbolo, no la bolsa: se comprueba por la divisa de la comisión o el pair ID.
- La fecha no admite texto: hay que usar el calendario (por defecto pone hoy).
- El precio sale relleno con el actual: hay que cambiarlo.
- La comisión no aparece luego en las tablas de Posiciones ni de Transacciones.

## Mensaje tipo para la extensión
Incluir, además de las operaciones (valor, bolsa, símbolo de Investing, cantidad, precio con divisa, comisión, fecha):
comprobar cada campo antes de guardar; bolsa indicada y nunca ADR; no duplicar si ya existe la misma fecha y cantidad;
no tocar nada más; parar y preguntar si algo no cuadra; al final, tabla con lo guardado.
- **Ventas («Cerrar posición»): el campo es «Comisión total» y viene relleno con la comisión de la compra.** Lo que se pone ahí
  SUSTITUYE a la comisión de compra. Hay que poner la SUMA: comisión de compra + comisión de venta (Sanofi: 3,06 + 1,29 = 4,35).

## Historial
- 14/11/2026: pasadas T-0003, T-0004, T-0006, T-0008, T-0010 (12/11) y T-0011 a T-0014 y T-0016 (13/11).
  Valor de mercado en Investing tras añadirlas: 4.830,39 € (ledger al cierre del 13/11: 4.825,25 € en posiciones;
  la diferencia es el tipo de cambio que usa Investing).
- 16/11/2026: pasadas T-0018 a T-0022. Comprobación completa con la extensión en modo lectura: las 15 compras de Investing
  coinciden con el ledger (fecha, cantidad, precio, bolsa); sin duplicados. Valor de mercado a las 12:40: Investing
  7.256,82 € · ledger 7.254,02 € (diferencia de tipo de cambio).
- 23/11/2026: pasadas T-0023, T-0024, T-0026, T-0028 y T-0029 → **20/20 en Investing**. La extensión no devolvió la tabla de
  transacciones, solo el resumen: 20 posiciones, sin duplicados (en Mapfre el primer clic no guardó; comprobó que solo hay una).
  Valor de mercado a las 12:24: Investing 9.283,20 € · ledger 9.279,34 € (diferencia de tipo de cambio).
  Después, con la tabla completa: **20/20 transacciones coinciden con el ledger** (fecha, valor, cantidad, precio, divisa), sin filas sobrantes.
- 27/11/2026: venta de Sanofi (T-0032) cerrada en Investing. Las 19 posiciones abiertas coinciden con el ledger.
  Valor a las 13:35–13:39: Investing 9.211,25 € · ledger 9.205,90 €. La comisión se metió como 1,29 en vez de 4,35 (ver arriba):
  Investing daba +2,41 € y el ledger −0,65 €. Ale la corrigió a 4,35 el mismo día: Investing muestra ya −0,65 €, igual que el ledger.

- 04/12/2026 12:43–12:48: comprobación completa en modo lectura. 19/19 abiertas coinciden (cantidad y precio de compra);
  Sanofi cerrada con −0,65 €. Valor de las posiciones: Investing 9.373,50 € · ledger 9.372,17 € (1,33 € de diferencia).
  B/P: Investing +77,70 € · ledger +114,53 € (+1,15%). La diferencia (≈ 37 €) se explica así:
  +30,86 € de dividendos (Investing no los registra) + 22,08 € de efecto divisa (Investing convierte el coste de compra
  al tipo de cambio de HOY, así que no cuenta lo que han subido libra, corona y dólar canadiense desde la compra)
  − ≈ 15,6 € de costes de cambio de divisa (Investing no los conoce) ≈ 37,3 €. Residuo < 1 € (horas distintas, redondeo).
  Detalles sin importancia: Investing da −0,07% en Sanofi (el % real es −0,15%) y muestra el precio de NWG con punto decimal.

- 08/12/2026 20:27–20:28: venta de Imperial Brands (T-0035) cerrada en Investing (lote del 18/11, 14 a 3.599 GBp, comisión
  total 4,10 £). Investing da +116,83 €, que es +97,54 £ al tipo de cambio de hoy, así que la comisión de 4,10 £ se guardó (con 3,05 £
  saldrían 118,09 €). Comprobación en modo lectura: **18/18 abiertas coinciden con el ledger** (fecha, cantidad, precio), sin
  duplicados ni ADR. Valor de las posiciones en Investing: 8.785,79 €. Abiertas −20,07 €; cerradas +116,18 € (IMB +116,83, SAN −0,65).
  Investing no muestra la comisión de las cerradas en ninguna parte: se deduce de la ganancia.

- 14/12/2026 12:18: compra de Edenred (T-0036) pasada: EDEN, París, pair 13146, 20 a 24,30 €, comisión 3,24 €.
  Comprobación en modo lectura: **19/19 abiertas coinciden con el ledger** (fecha, cantidad, precio), sin duplicados ni ADR.
  Cerradas sin cambios (IMB +116,83 €, SAN −0,65 €). Valor de las posiciones en Investing: 9.176,03 €; abiertas −118,48 € (−1,28%).

## Mensaje de comprobación (modo lectura)
Tras meter operaciones, pedir a la extensión que NO cambie nada y devuelva: (1) tabla de todas las transacciones
(Fecha | Valor | Símbolo | Bolsa | Pair ID | Tipo | Cantidad | Precio | Divisa | Comisión), (2) nº de posiciones, valor de
mercado y duplicados, (3) símbolos que no coincidan con el ticker. Se cruza con `ledger/operaciones.csv` antes de marcar.

Formato pedido desde el 08/12/2026 (va en el mismo mensaje que las operaciones, como «Parte B»): (1) operación guardada
(Fecha | Valor | Símbolo | Pair ID | Tipo | Cantidad | Precio | Divisa | Comisión total | Ganancia); (2) posiciones cerradas
(Valor | Símbolo | Fecha compra | Fecha venta | Cantidad | Precio compra | Precio venta | Divisa | Comisión total | Ganancia);
(3) abiertas, una fila por compra (Fecha | Valor | Símbolo | Bolsa | Pair ID | Cantidad | Precio compra | Divisa | Precio actual |
Valor de mercado € | Ganancia € y %); (4) resumen: nº de abiertas, valor total y hora, ganancia abiertas/cerradas, duplicados;
(5) incidencias. Precios copiados tal cual, sin redondear. La extensión deja el valor de mercado en divisa local en las
posiciones fuera del euro y lo convierte ella misma.
