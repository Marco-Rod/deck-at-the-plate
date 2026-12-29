"""
Módulo: runner_manager
========================
Función pura de base running: dados los corredores actuales y el evento de la
jugada, calcula el nuevo mapa de bases y las carreras anotadas.

Retorna: (new_runners, runs_scored, event_adjusted)
    - event_adjusted puede ser ``Event.DOUBLE_PLAY`` si se logró un doble play.
"""
from typing import Tuple
import random
import logging

from app.core.enums import Event, RunnerBase
from app.core.engine_types import Runners

logger = logging.getLogger(__name__)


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
    outs_before: outs que había ANTES de la jugada. Con dos outs no puede haber
        doble play: el primer out ya termina la media entrada.
    sacrifice_bunt: el OUT_GROUND viene de un toque exitoso. El bateador es out
        y cada corredor avanza una base; el de tercera anota.
    Retorna: (new_runners_dict, runs_scored, event_adjusted)
             - event_adjusted puede ser "DOUBLE_PLAY" si se logró un doble play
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
        if r3: 
            runs += 1
        if r2: 
            new_runners["3b"] = r2  # Avanza a 3B en lugar de anotar directo
        if r1: 
            new_runners["2b"] = r1
        new_runners["1b"] = current_batter_id
    # --- HIT DOBLE (HIT_2B) ---
    elif event == Event.HIT_2B:
        if r3: runs += 1
        if r2: runs += 1
        if r1: new_runners["3b"] = r1
        new_runners["2b"] = current_batter_id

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
            # ⭐ ESPECIAL: Si hay bases llenas, el doble play es automático (100%)
            if r1 is not None and r2 is not None and r3 is not None:
                dp_chance = 1.0  # Bases llenas = doble play garantizado
                logger.debug("Bases llenas: doble play automatico (100% chance)")
            else:
                # Probabilidad base: ~75% en MLB para ground balls con runner en 1B
                dp_chance = 0.75
                # Ajustar por si también hay corredor en 2B (más difícil el doble play)
                if r2 is not None:
                    dp_chance = 0.65  # 65% con corredor en ambas
            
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
            else:
                # ❌ No se logró el doble play, solo out del bateador
                # Los corredores se quedan donde están (no avanzan en un ground out)
                new_runners = {"1b": r1, "2b": r2, "3b": r3}
        else:
            # Sin corredor en 1B o fly ball → out normal sin avance
            new_runners = {"1b": r1, "2b": r2, "3b": r3}

    # --- OUTS SIN CAMBIO EN BASES (otros eventos) ---
    else:
        new_runners = {"1b": r1, "2b": r2, "3b": r3}

    return new_runners, runs, event_adjusted