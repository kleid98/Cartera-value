# RESUMEN DE SESIÓN — Cartera VALUE ex-USA

> **Qué es este archivo:** el documento de traspaso para que una sesión nueva de Claude Code, que no ha visto nada de lo
> hablado, pueda seguir el proyecto donde se dejó. Generado el **viernes 04/12/2026 a las 13:05 (Madrid)**. Se sobrescribe
> en cada limpieza: solo vale la última versión. Para continuar, basta con decirle a Claude: *"lee RESUMEN-SESION.md y sigue"*.

---

## 1. Qué es el proyecto y en qué punto está

Es una **cartera value simulada de 10.000 €** que Claude gestiona como si operase en IBKR durante al menos un año. Las compras
son de unos 500 €, con un máximo de 20 valores y sin empresas de EE. UU. Cada compra se decide con el **EV de 4 escenarios a
3 años** y pasa por un **comité de dos agentes**: uno bajista y un valorador ciego. **Cuatro tareas programadas la gestionan
solas cada día.** Ale copia las operaciones en Investing con la extensión Claude en Chrome. El manual de operación es
`CLAUDE.md` y las reglas numéricas están en `config/reglas.json`.

**Estado a 04/12/2026, 13:05:**
- **La Fase 0 terminó el 20/11 con 20/20 posiciones**, todas 🟡 provisionales. Ninguna candidata llegaba al umbral de TIR.
- **Valor total: 10.114,53 € (+1,15%)** a las 12:48 del 04/12. Al cierre del 03/12 eran 10.074 € (+0,74%), frente al −0,29% del
  MSCI Europe Value (la referencia, CEMS.DE).
- **Ventas hasta ahora:**
  - **Sanofi (24/11):** tesis rota (la compra de Insmed con deuda); resultado −0,65 €.
  - **Imperial Brands (hoy, a medias):** orden `O-0023` de VENTA de 14 IMB.L, PASIVA, a 3.599 p, lanzada a las 12:59 y
    **PENDIENTE**. La APERTURA_US de esta tarde (~16:04) la valida y avisa al móvil. Ver la sección 5.
- **Posiciones (19, IMB incluida hasta que se ejecute):** IMB.L, LNR.TO, AYV.PA, FNTN.DE, BP.L, NOVO-B.CO, AD.AS, EN.PA, SCR.PA,
  CNA.L, NWG.L, NN.AS, AZM.MI, HBR.L, MG.TO, MAP.MC, BNP.PA, ISP.MI, TEP.PA.
- **Caja: 742 €**, que pasarán a ~1.340 € cuando se venda IMB. Habrá **2 huecos libres**. Ahora mismo no entra nada porque
  ninguna candidata cumple las reglas, y la caja ociosa es aceptable según las reglas.
- **Investing:** al día y comprobado el 04/12 (19/19 posiciones y Sanofi cerrada). Falta pasar la venta de IMB cuando se ejecute.

## 2. Decisiones clave y por qué (no reabrirlas)

Las reglas numéricas están en `config/reglas.json` y no se cambian sin acuerdo de Ale. Las que siguen son las del arranque
(del 07 al 10/11): todas siguen vigentes y están detalladas en `CLAUDE.md`.
- **Base:** cartera 100% virtual; el repo es la fuente de verdad. IBKR Tiered con stamp duty, TTF, ITF y FX; sin IRPF.
  Universo sin EE. UU. y sin ADR, con Japón y Canadá hasta el 30%. Filtros duros. Venta solo por 4 motivos. Sin stop-loss.
  **Nunca se registran operaciones con fecha pasada.**
- **Umbral de TIR: 10% en zona euro y 12% fuera** (antes 15%/17%). La P(desastre) del comité es la media de las tres.
- **Las provisionales están exentas de la venta por TIR < 5% durante sus primeras 8 semanas** (regla del 09/11).
- **Grupo financiero = un solo riesgo:** si pesa más del 30% a coste, no entra ninguna financiera nueva. Hoy pesa ~40%.
- **Ficha de entrada y salida:** en cada operación se explica el porqué y el precio objetivo. `CLAUDE.md` §4.1.
- **El 11/11 se perdió (incidente 403) y no se reconstruye:** sería registrar con fecha pasada.

**Decisiones tomadas en esta sesión (del 13/11 al 04/12):**
- **Investing lo rellena Ale con la extensión Claude en Chrome.** Claude prepara el mensaje y, después, cruza lo que devuelve
  Investing con el ledger antes de marcar con `investing-marcar`. Usar Bright Data o el ordenador de Ale se descartó porque
  habría que darle a Claude la contraseña de Investing y su sistema bloquea los inicios de sesión.
- **Venta de Imperial Brands (04/12).** Ale delegó la decisión: «eres el gestor; si el EV de mantener es negativo, vende».
  - **La cuenta:** a 3.603 p la TIR residual es del **1,6%** (objetivo base 3.700 p). El mercado ya descuenta un ~70% de
    probabilidad de una oferta firme de Altria/JT; sin oferta volvería a unos 2.950 p. Con una probabilidad del 55%, el valor
    esperado de mantener es de un −3,7%.
  - **La exención de 8 semanas no se aplicó.** Se pensó para lo que entró con TIR baja, no para retener algo que ya alcanzó
    su objetivo. Es **una excepción para IMB, no un cambio de regla**: `reglas.json` sigue igual.
  - **Está registrado** en `tesis/IMB.L.md` (historial) y en `diario/2026-12-04.md`.
- **Precios de Londres en Investing con 2 decimales** (antes salía 158,3 en vez de 158,35). Arreglado en `scripts/cartera.py`.
- **En las ventas, Investing pide una «Comisión total»** que SUSTITUYE a la de compra, así que hay que poner compra + venta.
  `cartera.py investing` ya lo indica: «Comisión total: X (compra A + venta B)».
- **Autocompactación:** Ale la dejó en «auto», cerca de 400k tokens (`/autocompact auto all`).

## 3. Qué se ha creado (rutas exactas)

**Repositorio:** `kleid98/Cartera-value`. Todo se trabaja y se sube a **`main`** (autorizado por Ale). Las ejecuciones
programadas también suben a `main`. Queda una rama vieja, `prueba-permisos`, que es inofensiva.

**Configuración:**
- `config/reglas.json`, `config/mercados.json`, `config/fiscalidad.json`, `config/universo.csv` (575 empresas).
- `config/panel.json` con las URL del panel y de la web.
- `config/tareas.json` con los IDs de las tareas y la historia del incidente.
- **`config/prompts/APERTURA_UE.md`, `APERTURA_US.md`, `CIERRE.md` y `DOMINGO.md`:** lo que hace cada ejecución. Las tareas solo
  dicen «lee este fichero y síguelo», así que **para cambiar una ejecución se edita su fichero**.

**Scripts** (`scripts/`):
- `cartera.py` es el motor. Comandos: `validar`, `orden`, `anular`, `dividendos`, `estado [--cierre]`, `investing` e
  `investing-marcar`.
- `ev.py` admite `--precio-hoy`, `--precio` y `--ciego`.
- Los demás: `ficha.py`, `comite.py`, `comite_registrar.py`, `cribado.py`, `panel.py`, `web.py` (web de seguimiento) y
  `equiduct.js`.
- `test_motor.py`: 10 pruebas; **hay que ejecutarlas tras cualquier cambio en `scripts/`**.

**Datos:**
- **`tesis/`:** 42 tesis (las 20 de la Fase 0 y las descartadas o candidatas: EDEN.PA, JD.L, EDV.L, NESTE.HE, SHEL.L, MX.TO,
  ITV.L, CVE.TO…). Plantilla en `plantillas/tesis.md` y prompts del comité en `comite/`.
- **`ledger/`:**
  - `operaciones.csv`: de T-0001 a T-0034, solo se añaden filas. Incluye la venta de SAN (T-0032) y los dividendos de ISP,
    LNR, MAP e IMB (T-0030, T-0031, T-0033 y T-0034).
  - `ordenes.csv`: de O-0001 a O-0023.
  - `cartera.json`, `historico.csv`, `predicciones.csv` y `descartadas.csv` (21 en seguimiento «en papel»).
- **`diario/`:** un fichero por día desde el 10/11. Hoy: `diario/2026-12-04.md`.
- **`informes/`:** `semana-2026-46/47/48.md`, `mes-2026-11.md` y `revision-2026-11-09.md`. El semanal 49 se escribe esta noche.
- **`plan/`:** `fase0.md` (histórico), `candidatos.md`, `cribado.csv` y `calendario.md`.
- **`investing/`:**
  - `pendiente.md`: lo que queda por pasar.
  - `estado.json`: lo ya pasado (de T-0003 a T-0032).
  - **`extension-chrome.md`:** símbolos de Investing que difieren del ticker (con pair IDs), cómo funciona el formulario, la
    comisión total en ventas, el mensaje de comprobación en modo lectura y el historial de comprobaciones.

**Panel y web:**
- Panel (Dashboard): https://claude.ai/artifact/46h4ity964Kmw8rMaB8dxR
- Web de seguimiento: https://claude.ai/artifact/EE1Ksnx5i6F557Xsgo1LTo
- Las actualiza el CIERRE cada noche.

**Tareas programadas** (todas activas, con el repo adjunto y funcionando; se ha comprobado que cada una sube su commit):

| Ejecución | ID | Horario |
|---|---|---|
| APERTURA_UE | `trig_01CEGapUaBpMEvxHmy3HZAt8` | `CRON_TZ=Europe/Madrid 34 9 * * 1-5` |
| APERTURA_US | `trig_01AikUWcNyEwnr1XY35S6jAY` | `CRON_TZ=America/New_York 4 10 * * 1-5` |
| CIERRE | `trig_01Q31HxP6FUV3dPWk9v1Rt2a` | `CRON_TZ=America/New_York 4 17 * * 1-5` |
| DOMINGO | `trig_01UnKHPrvh2AaPgsFJfzg9PC` | `CRON_TZ=Europe/Madrid 4 18 * * 0` |

Solo queda un resto desactivado: el aviso «Activar tareas de entre semana (Fase 0)» (`trig_011kX84TnoPyCTLQZhcETF4c`). Ale
puede borrarlo en claude.ai/code/routines; el sistema no deja a Claude borrar tareas. Los 8 chats de prueba ya están archivados.

## 4. Credenciales

No hay credenciales propias. Yahoo, BCE/Frankfurter, Equiduct e IBKR son fuentes públicas. GitHub va con la integración de la
sesión y, en las tareas, con el repositorio adjunto en su configuración. **La contraseña de Investing nunca pasa por Claude.**

## 5. Pendiente, en este orden

1. **Venta de IMB (`O-0023`), a medias:**
   - **Si se ejecuta hoy** (lo comprueba la APERTURA_US de ~16:04): prepararle a Ale el mensaje para la extensión de Chrome.
     Es «Cerrar posición» de Imperial Brands (IMB, Londres, pair 6569), compra del 18/11 de 14 acciones a 2.873 p, fecha y
     precio de la venta. Comisión total = compra 3,05 GBP + venta (~1,05 GBP); `cartera.py investing` da la cifra exacta.
     Después, cruzar con el ledger y marcar.
   - **Si caduca sin ejecutarse:** relanzarla en la siguiente APERTURA_UE (PASIVA; al 3.er día, AGRESIVA). Está anotado en
     el diario para las ejecuciones programadas. Solo se reconsidera si antes sale una **oferta firme** de Altria o JT.
2. **Dos huecos libres y ~1.340 € de caja.** Las ejecuciones diarias vigilan a las candidatas:
   - **Edenred (EDEN.PA):** tiene tesis y comité. Entra si baja de unos 24,45 €.
   - **JD.L:** tesis rota el 19/11. El DOMINGO 06/12 se valora reescribirla con comité.
   - **Financieras:** no entra ninguna nueva mientras el grupo pese más del 30%.
3. **Esta noche (CIERRE del viernes):** informe semanal 49.
4. **Fechas a vigilar:**
   - IMB: plazo de Altria el 24/12, por si la venta no se hubiera ejecutado.
   - Magna y Linamar: arancel del 01/01/2027; se revisan juntas.
   - Azimut: medidas correctoras de la Banca d'Italia (pendiente) y TNB (20/12).
   - BP: estrategia en diciembre.
   - Teleperformance: −12% y la más débil; sin condición de invalidación tocada.
   - **13/01/2027: terminan las 8 semanas de las primeras provisionales.** Desde entonces se les aplica la venta por
     TIR < 5%, así que habrá que revisarlas una por una (BP, LNR, AD… tienen TIR bajas).
5. **Investing:** después de cada operación ejecutada, el mismo proceso: mensaje → Ale → comprobación → marcar.

## 6. Cosas a tener en cuenta

**Investing frente al ledger (para no alarmarse):**
- Investing **no cuenta la caja**: por eso marca ~9.370 € en vez de ~10.110 €.
- Investing **no registra los dividendos** (~31 €) ni los **costes de cambio de divisa** (~15,6 €).
- Investing **convierte lo pagado al tipo de cambio de hoy**, así que no cuenta lo que han subido la libra, la corona y el dólar
  canadiense desde la compra (~22 €).
- Por todo eso, el 04/12 marcaba +77,70 € de ganancia frente a +114,53 € del ledger. **La cifra buena es siempre la del
  ledger.**
- Los símbolos de Investing que difieren del ticker están en `investing/extension-chrome.md`. Por ejemplo: SAN → SASY,
  AZM → AZMT, EN → BOUY, FNTN → FNTGn, TEP → TEPRF, SCR → SCOR, NOVO-B → NOVOb.

**Datos de mercado:**
- Las velas de 1 minuto llegan con retraso: una orden recién lanzada suele seguir PENDIENTE un rato.
- Yahoo funciona con `User-Agent: Mozilla/5.0`; Londres cotiza en GBX.
- Equiduct funciona en vivo.

**Incidente del 11/11 (resuelto):** una tarea sin el repo adjunto da 403 al hacer push y se pierde todo. **Comprobar siempre que
el push ha funcionado.** Si se crea una tarea nueva, probar un disparo real.

**Límite de uso:**
- Ale prefiere ir despacio y parar hacia el ~80% del límite de 5 horas (no se puede leer desde la sesión: hay que estimarlo).
- Un comité cuesta ~220–270k tokens y una tesis con el analista ~140–155k. Agentes de uno en uno, o como mucho el par del
  comité.
- Las conversaciones largas gastan más: mejor `/clear` más este resumen.

**Permisos:** el sistema bloquea a Claude el borrado de tareas programadas y de ramas (`delete_trigger` da error a menudo). Que
lo haga Ale desde la web.

## 7. Preferencias de Ale para este proyecto

- Todo en español y en lenguaje llano; quiere ver **cómo y por qué** se gestionan los cambios.
- Desde el 04/12 le pide a Claude que **actúe como gestor**: que decida por EV y lo explique. Los **cambios de reglas** se le
  siguen planteando a él.
- Sigue el proyecto desde el móvil. Cuando haya que pasarle algo a la extensión de Chrome, darle **el texto listo para pegar**,
  y después **otro texto de comprobación** para que la extensión devuelva una tabla que Claude cruza con el ledger.
- Prefiere ir despacio antes que quemar el límite de uso.
- El resto, ver `CLAUDE.md`.
