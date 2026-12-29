"""
Módulo: runner_manager
========================
Función pura de base running: dados los corredores actuales y el evento de la
jugada, calcula el nuevo mapa de bases y las carreras anotadas.

Retorna: (new_runners, runs_scored, event_adjusted)
    - event_adjusted puede ser ``Event.DOUBLE_PLAY`` si se logró un doble play,
      ``Event.FORCE_OUT`` si el out fue el corredor de primera en segunda, o
      ``Event.SACRIFICE_FLY`` si el corredor de tercera anotó en un elevado.
"""
from typing import Tuple
import random
import logging

from app.core.enums import Event, RunnerBase
from app.core.engine_types import Runners

logger = logging.getLogger(__name__)

# --- Avance de corredores en outs con menos de dos outs ---
# Medido sobre las jugadas de 700 partidos de MLB 2025 (muestra al azar,
# statsapi.mlb.com). Entre paréntesis, los casos de cada medición.
#
# Elevados: incluye líneas y globos, igual que OUT_FLY en el motor.
SAC_FLY_SCORE_CHANCE = 0.59             # 3B anota en un out por aire (612)
SAC_FLY_SECOND_ADVANCE_CHANCE = 0.41    # ...y además 2B pasa a 3B (201)
# Roletazos en los que el único out es el bateador.
GROUNDER_THIRD_SCORES_CHANCE = 0.55     # 3B anota, sin corredor en 1B (172)
GROUNDER_THIRD_SCORES_WITH_FIRST_CHANCE = 0.83  # 3B anota, con corredor en 1B (36)
GROUNDER_SECOND_ADVANCE_CHANCE = 0.70   # 2B pasa a 3B libre (490)
# Roletazos con corredor en 1B que no terminan en doble play: el out es el
# corredor de primera en segunda, y no el bateador. Medido aparte, en 1,200
# partidos de MLB 2025; no cuenta los outs en tercera ni en home.
FORCE_OUT_AT_SECOND_CHANCE = 0.56       # (1,748)
# Doble play en un roletazo de out con corredor en 1B y menos de dos outs,
# medido en 900 partidos de MLB 2026.
DOUBLE_PLAY_CHANCE = 0.46               # sólo 1B ocupada (1,673)
DOUBLE_PLAY_MORE_RUNNERS_CHANCE = 0.41  # con más corredores (994)

# --- Bases extra en hits, según los outs antes de la jugada (0, 1, 2) ---
# Medido en 700 partidos de MLB 2026. Con dos outs el corredor sale con el batazo.
SINGLE_SECOND_SCORES_CHANCE = (0.39, 0.56, 0.80)   # 2B anota en sencillo (1,460)
SINGLE_FIRST_TO_THIRD_CHANCE = (0.24, 0.25, 0.36)  # 1B llega a 3B libre (2,778)
DOUBLE_FIRST_SCORES_CHANCE = (0.16, 0.36, 0.53)    # 1B anota en doble (696)


def _takes_extra_base(chance_by_outs: Tuple[float, float, float], outs_before: int) -> bool:
    return random.random() < chance_by_outs[min(outs_before, 2)]


def _advance_on_single(r1, r2, r3, batter, outs_before: int) -> Tuple[Runners, int]:
    """Sencillo: 3B anota; 2B puede anotar y 1B puede llegar a tercera si queda libre."""
    runs = 1 if r3 else 0
    r3 = None
    if r2:
        if _takes_extra_base(SINGLE_SECOND_SCORES_CHANCE, outs_before):
            runs += 1
        else:
            r3 = r2
        r2 = None
    if r1:
        if not r3 and _takes_extra_base(SINGLE_FIRST_TO_THIRD_CHANCE, outs_before):
            r3 = r1
        else:
            r2 = r1
    return {"1b": batter, "2b": r2, "3b": r3}, runs


def _advance_on_double(r1, r2, r3, batter, outs_before: int) -> Tuple[Runners, int]:
    """Doble: 2B y 3B anotan; el corredor de primera puede anotar o queda en tercera."""
    runs = (1 if r3 else 0) + (1 if r2 else 0)
    r3 = None
    if r1:
        if _takes_extra_base(DOUBLE_FIRST_SCORES_CHANCE, outs_before):
            runs += 1
        else:
            r3 = r1
    return {"1b": None, "2b": batter, "3b": r3}, runs


def _advance_on_grounder(r1, r2, r3) -> Tuple[Runners, int]:
    """
    Roletazo en el que sólo el bateador es out, con menos de dos outs.

    El corredor de primera va obligado a segunda, y obliga a los que tenga
    delante. Los no obligados avanzan según la frecuencia medida.
    """
    runs = 0
    if r3:
        if r1 and r2:
            scores = True
        else:
            scores = random.random() < (
                GROUNDER_THIRD_SCORES_WITH_FIRST_CHANCE if r1 else GROUNDER_THIRD_SCORES_CHANCE
            )
        if scores:
            runs, r3 = 1, None
    if r2 and not r3 and (r1 or random.random() < GROUNDER_SECOND_ADVANCE_CHANCE):
        r2, r3 = None, r2
    if r1:
        r1, r2 = None, r1
    return {"1b": r1, "2b": r2, "3b": r3}, runs


def _force_out_at_second(r2, r3, batter) -> Tuple[Runners, int]:
    """
    Roletazo con el corredor de primera out en segunda y el bateador a salvo.

    El de segunda va obligado a tercera. El de tercera anota siempre: en MLB
    2025 lo hizo en 77 de 80 casos con corredores en primera y tercera, y con
    bases llenas va obligado.
    """
    return {"1b": batter, "2b": None, "3b": r2}, 1 if r3 else 0


def _advance_on_fly(r1, r2, r3) -> Tuple[Runners, int]:
    """Out por aire con menos de dos outs: el corredor de tercera puede anotar."""
    if not r3 or random.random() >= SAC_FLY_SCORE_CHANCE:
        return {"1b": r1, "2b": r2, "3b": r3}, 0
    r3 = None
    if r2 and random.random() < SAC_FLY_SECOND_ADVANCE_CHANCE:
        r2, r3 = None, r2
    return {"1b": r1, "2b": r2, "3b": r3}, 1


def advance_runners(
    runners: Runners,
    event: str,
    current_batter_id: str = "BATTER",
    *,
    outs_before: int = 0,
    sacrifice_bunt: bool = False,
) -> Tuple[Runners, int, str]:
    """
    Calcula el nuevo estado de las bases y el número de carreras anotadas.
    
    runners: {"1b": id_or_None, "2b": id_or_None, "3b": id_or_None}
    outs_before: outs que había ANTES de la jugada (0 a 2). Con dos outs no puede haber
        doble play: el primer out ya termina la media entrada.
    sacrifice_bunt: el OUT_GROUND viene de un toque exitoso. El bateador es out
        y cada corredor avanza una base; el de tercera anota.
    Retorna: (new_runners_dict, runs_scored, event_adjusted)
             - event_adjusted puede ser "DOUBLE_PLAY" si se logró un doble play
               "FORCE_OUT" si el out fue el corredor de primera en segunda,
               o "SACRIFICE_FLY" si un elevado trajo una carrera
    """
    new_runners: Runners = {"1b": None, "2b": None, "3b": None}
    runs = 0
    event_adjusted = event

    r1 = runners.get(RunnerBase.FIRST)
    r2 = runners.get(RunnerBase.SECOND)
    r3 = runners.get(RunnerBase.THIRD)

    # --- BASE POR BOLAS (WALK) ---
    if event == Event.WALK:
        if r1:
            new_runners["1b"] = current_batter_id
            if r2:
                new_runners["2b"] = r1
                if r3:
                    new_runners["3b"] = r2
                    runs += 1  # R3 anota por avance forzado
                else:
                    new_runners["3b"] = r2
            else:
                new_runners["2b"] = r1
                new_runners["3b"] = r3
        else:
            new_runners["1b"] = current_batter_id
            new_runners["2b"] = r2
            new_runners["3b"] = r3

    # --- HIT SENCILLO (HIT_1B) ---
    elif event == Event.HIT_1B:
        new_runners, runs = _advance_on_single(r1, r2, r3, current_batter_id, outs_before)

    # --- HIT DOBLE (HIT_2B) ---
    elif event == Event.HIT_2B:
        new_runners, runs = _advance_on_double(r1, r2, r3, current_batter_id, outs_before)

    # --- HIT TRIPLE (HIT_3B) ---
    elif event == Event.HIT_3B:
        if r3: runs += 1
        if r2: runs += 1
        if r1: runs += 1
        new_runners["3b"] = current_batter_id

    # --- HOME RUN ---
    elif event == Event.HOME_RUN:
        runs += 1  # El bateador
        if r1: runs += 1
        if r2: runs += 1
        if r3: runs += 1
        # Las bases quedan vacías (new_runners en Nones)

    # --- TOQUE DE SACRIFICIO ---
    elif sacrifice_bunt and event == Event.OUT_GROUND:
        if r3:
            runs += 1
        new_runners = {"1b": None, "2b": r1, "3b": r2}

    # --- OUTS EN JUEGO (OUT_GROUND, OUT_FLY) ---
    # Posible DOUBLE PLAY si hay corredor en 1B y es roletazo al cuadro
    elif event in (Event.OUT_GROUND, Event.OUT_FLY):
        # Detectar doble play: corredor en 1B + roletazo al cuadro (OUT_GROUND)
        # con menos de dos outs.
        if event == Event.OUT_GROUND and r1 is not None and outs_before < 2:
            # Hay corredor en primera → intentar doble play
            dp_chance = DOUBLE_PLAY_MORE_RUNNERS_CHANCE if (r2 or r3) else DOUBLE_PLAY_CHANCE

            if random.random() < dp_chance:
                # ✅ DOBLE PLAY: corredor en 1B out en 2B, bateador out en 1B
                # Regla de doble play:
                # - Corredor en 1B → OUT en 2B (fuerza)
                # - Bateador → OUT en 1B
                # - Corredor en 2B → Avanza a 3B (fuerza de 1B out)
                # - Corredor en 3B → Anota (fuerza por out en 1B y 2B)
                logger.debug("Doble play: corredor en 1B (%s) out en 2B + bateador out en 1B", r1)
                event_adjusted = Event.DOUBLE_PLAY
                
                # Aplicar fuerza y anotación:
                # r3 anota siempre en DP (fuerza de dos outs)
                if r3:
                    runs = 1
                else:
                    runs = 0
                
                # r2 avanza a 3B (fuerza de 1B out)
                # r1 es out en 2B
                new_runners = {
                    "1b": None,           # Bateador out en 1B
                    "2b": None,           # r1 out en 2B
                    "3b": r2 if r2 else None  # r2 avanza a 3B o queda vacío
                }
            elif random.random() < FORCE_OUT_AT_SECOND_CHANCE:
                new_runners, runs = _force_out_at_second(r2, r3, current_batter_id)
                event_adjusted = Event.FORCE_OUT
            else:
                # ❌ No se logró el doble play, solo out del bateador
                new_runners, runs = _advance_on_grounder(r1, r2, r3)
        elif event == Event.OUT_GROUND and outs_before < 2:
            new_runners, runs = _advance_on_grounder(r1, r2, r3)
        elif event == Event.OUT_FLY and outs_before < 2:
            new_runners, runs = _advance_on_fly(r1, r2, r3)
            if runs:
                event_adjusted = Event.SACRIFICE_FLY
        else:
            # Con dos outs, el del bateador termina la media entrada
            new_runners = {"1b": r1, "2b": r2, "3b": r3}

    # --- OUTS SIN CAMBIO EN BASES (otros eventos) ---
    else:
        new_runners = {"1b": r1, "2b": r2, "3b": r3}

    return new_runners, runs, event_adjusted