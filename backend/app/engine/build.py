"""Marcadores de versión del motor (GAMEPLAY-PROVENANCE-001).

El plan maestro (secciones 8 y 39 del documento de validación) exige que toda
partida quede ligada a la versión de reglas y del engine utilizadas. Este
módulo es la fuente autoritativa de esos marcadores; no depende de la BD.

## Tres ejes, no uno

Antes estas cuatro preguntas tenían una sola respuesta ambigua. Ahora son
distintas y cada una tiene su constante:

| Eje | Constante | Responde a |
| --- | --- | --- |
| Reglas | ``GAMEPLAY_RULES_VERSION`` | ¿Qué reglas semánticas de juego aplican? |
| Motor | ``ENGINE_VERSION`` | ¿Qué versión semántica del motor? |
| Build | ``ENGINE_BUILD`` | ¿Qué código exacto estaba desplegado? |

La distinción importa: reetiquetar ``GAMEPLAY_RULES_VERSION`` para registrar
un bug fix mezclaría "cambió el comportamiento" con "cambió el diseño del
juego", y volvería imposible auditar si una diferencia observada viene de una
regla o de una corrección.

## Ancla histórica congelada

``CALIBRATED_BASELINE_V1_ENGINE_BUILD`` es la revisión contra la que
CALIBRATED-BASELINE-v1 (003A) demuestra que los mecanismos congelados siguen
idénticos. No se mueve nunca. ``ENGINE_BUILD`` sí se mueve, y por eso dejar
el rótulo viejo en pie "para que test_baseline siga apuntando al mismo valor"
convertiría la provenance en una mentira: el runtime ya no sería ese build.

## Bumps aplicados

- ``rules-1.0-lab`` → ``rules-1.0``: el sufijo ``lab`` tenía sentido mientras
  se calibraba. Fatigue v2, Plate Discipline y Stuff (k=.30 / α=.50) ya
  pasaron acceptance productivo, así que el primer provenance real de las
  partidas arranca con un rótulo limpio.
- ``ENGINE_BUILD`` → ``engine-20261001-datap4``: el fix de
  ``Position.PITCHER`` (DATA-AUDIT-001) cambió comportamiento observable
  para 403 cartas del catálogo activo, aunque no tocara
  ``calculator.py``. Se bumpea el build; las reglas NO cambian, porque fue
  una corrección de clasificación de dominio, no una regla nueva.
- ``ENGINE_BUILD`` → ``engine-20261229-reglas``: corrige carreras heredadas en
  ponches, doble play con dos outs, corredor de extra innings del equipo
  equivocado, toque con corredor en tercera y robos imposibles. Son
  correcciones de errores: las reglas y las probabilidades NO cambian.
- ``ENGINE_BUILD`` → ``engine-20261229-manos`` y ``GAMEPLAY_RULES_VERSION`` →
  ``rules-1.1``: el Poder neutro pasa de 50 a 70, el centro real de las cartas,
  y cada turno considera el desempeño contra zurdos o derechos. Las
  probabilidades SÍ cambian, por eso también se mueven las reglas.
- ``ENGINE_BUILD`` → ``engine-20261229-historial`` y ``GAMEPLAY_RULES_VERSION``
  → ``rules-1.2``: cada turno considera también el historial directo de carrera
  entre el pitcher y el bateador.
- ``ENGINE_BUILD`` → ``engine-20261229-avances`` y ``GAMEPLAY_RULES_VERSION`` →
  ``rules-1.3``: con menos de dos outs, el corredor de tercera puede anotar en
  un elevado (``SACRIFICE_FLY``) y los corredores avanzan en los roletazos.
- ``ENGINE_BUILD`` → ``engine-20261229-forzado`` y ``GAMEPLAY_RULES_VERSION`` →
  ``rules-1.4``: un roletazo con corredor en primera que no termina en doble
  play puede ser out forzado en segunda (``FORCE_OUT``), con el bateador a salvo.
- ``ENGINE_BUILD`` → ``engine-20261229-frecuencias`` y ``GAMEPLAY_RULES_VERSION``
  → ``rules-1.5``: hits, abanicados, fouls, doble play y bases extra calibrados
  contra MLB 2026. El strike cantado y el swing de la CPU dependen de la cuenta,
  y el pitcher ataca más a un equipo que deja pasar de más.
- ``ENGINE_BUILD`` → ``engine-20261229-tacticas``: las cartas tácticas existen en
  toda base, se guardan al activarlas y sólo valen para su rol. Las reglas NO
  cambian: es la corrección de un efecto que nunca llegaba a la jugada.
- ``ENGINE_VERSION`` nace como ``engine-1.0``: todavía no existe una versión
  semántica real del motor, pero reservarla ahora evita otra migración.
"""

ENGINE_BUILD = "engine-20261229-tacticas"

ENGINE_VERSION = "engine-1.0"

GAMEPLAY_RULES_VERSION = "rules-1.5"

# Revisión congelada de CALIBRATED-BASELINE-v1 (003A). No representa el runtime
# actual; es la referencia histórica contra la que se compara.
CALIBRATED_BASELINE_V1_ENGINE_BUILD = "4ee14a8"
