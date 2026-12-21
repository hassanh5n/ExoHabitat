"""Offline intent recognition and trusted rendering of tool evidence."""
import re

from ..data import CATALOG
from ..schemas.mission import (
    ActionRequest, ActionResponse, AgentResponse, BaseTelemetry, CropOutcome, StructureOutcome,
)
from .tools import CURATED_IDS, Context, Deployment, MissionTools, Planting, Scouting, Telemetry, failed

ITEMS = {
    "solar_array": r"solar(?: (?:panels?|arrays?))?",
    "nuclear_rtg": r"(?:nuclear(?: rtg)?|rtgs?)",
    "battery_bank": r"batter(?:ies|y)(?: bank)?",
    "pressurized_dome": r"(?:pressuri[sz]ed )?domes?",
    "aerostat_platform": r"aerostat(?: platform)?",
    "ice_drill": r"(?:ice )?drill",
    "regolith_scrubber": r"(?:regolith )?scrubber",
    "hydroponic_bay": r"hydroponic bay",
    "dwarf_potato": r"(?:dwarf )?potato(?:es)?",
    "dwarf_wheat": r"(?:dwarf )?wheat",
    "spirulina_algae": r"spirulina(?: algae)?|algae",
    "extremophile_lichen": r"(?:extremophile )?lichen",
}


def check_target(prompt: str, world_id: str) -> None:
    for target in CURATED_IDS:
        if target != world_id and re.search(rf"\b(?:on|onto|to|at|of) (?:the )?{target}\b", prompt.lower()):
            fix = " Use an orbital probe." if target in ("jupiter", "sun") else ""
            raise ValueError(f"Active world is {world_id}. Start a session for {target}.{fix}")


def requested_method(text: str):
    if re.search(r"\b(open air|outdoors?|outside|unprotected|without (?:a )?dome)\b", text):
        return "OPEN_AIR"
    if "hydroponic" in text:
        return "HYDROPONIC"
    if "scrubbed" in text:
        return "DOME_SCRUBBED"
    if "raw soil" in text:
        return "DOME_RAW_SOIL"
    return None


def offline_plan(request: ActionRequest) -> list[tuple[str, Context]]:
    text = (request.prompt or "").lower().replace("_", " ").replace("-", " ")
    action = request.action_type.upper()
    method = requested_method(text)
    if request.item_id:
        if request.item_id in CATALOG.structures and action in (
                "BUILD", "PLACE", "DEPLOY", "DEPLOY_STRUCTURE", "BUILD_STRUCTURE", "PLACE_STRUCTURE"):
            return [("evaluate_structure", Deployment(item_id=request.item_id, position=request.position))]
        if request.item_id in CATALOG.crops and action in ("PLANT", "PLANT_CROP", "GROW"):
            return [("evaluate_crop", Planting(crop_id=request.item_id, growing_method=method))]
        raise ValueError("Action type does not match the catalog item")
    if action in ("SCOUT", "ROVER", "DRIVE", "LAND"):
        text = "scout " + text
    elif action not in ("PROMPT", "CHAT", "COMMAND", "AI", "AGENT", "AI_PROMPT", "FREE_FORM") or not text:
        raise ValueError("Supply a menu action with an item or a command with a prompt")

    if re.search(r"\b(don't|do not|never) (build|deploy|install|plant|grow|place)\b", text):
        return [("get_world_physics_summary", Context())]
    plan = []
    if re.search(r"\b(scout|rover|drive|land|where|best (site|spot)|find a site|optimal)\b", text):
        objective = "SOLAR" if "solar" in text else "SHELTER" if "shelter" in text else "BALANCED"
        plan.append(("scout_optimal_build_site", Scouting(objective=objective)))
        if "where" in text or not re.search(r"\b(build|deploy|install|place|plant|grow|then)\b", text):
            return plan

    if "solar flux" in text or "solar radiation" in text:
        return [("get_world_physics_summary", Context())]
    matches = []
    for item, pattern in ITEMS.items():
        match = re.search(r"\b(?:" + pattern + r")\b", text)
        if match:
            matches.append((match.start(), item))
    for index, item in sorted(matches):
        if item in CATALOG.crops:
            plan.append(("evaluate_crop", Planting(crop_id=item, growing_method=method)))
        elif not re.search(r"\b(without|inside|in|no|using|with) (?:a |the )?$", text[:index]):
            plan.append(("evaluate_structure", Deployment(item_id=item, position=request.position)))
    if plan:
        return plan
    if re.search(r"\b(power|balance|telemetry|resources|base)\b", text):
        return [("compute_base_telemetry", Telemetry())]
    return [("get_world_physics_summary", Context())]


DIAGNOSES = {
    "LOW_PRESSURE": "The pressure is too low for outdoor growth",
    "RADIATION_LETHAL": "Radiation exceeds the safe limit",
    "NOT_TRAVERSABLE": "There is no traversable surface",
    "CRUSHED_OR_MELTED": "Pressure or temperature exceeds the equipment limit",
    "INSUFFICIENT_POWER": "Generation cannot cover the proposed load",
    "TOXIC_REGOLITH": "Untreated soil is toxic to this crop",
    "TOO_COLD": "The crop is below its minimum growing temperature",
}


def render(tools: MissionTools, *, fallback: bool) -> AgentResponse:
    """Never copy model prose. A failure in any step dominates the final verdict."""
    actions = [call.result for call in tools.trace
               if isinstance(call.result, (StructureOutcome, CropOutcome))]
    failure = next((result for result in actions if failed(result)), None)
    outcome = failure or (actions[-1] if actions else None)
    p = tools.world.physics
    ambient = (f"Ambient conditions are {p.surface_pressure_atm:g} atm and "
               f"{p.temp_mean_k:g} K ({p.temp_mean_k - 273.15:.2f} °C).")
    if outcome:
        if failure:
            reason = DIAGNOSES.get(failure.failure_code, "The proposed configuration failed")
            message = f"Failed. {reason} ({failure.failure_code}). "
        elif isinstance(outcome, CropOutcome):
            message = f"Crop viable at {outcome.yield_kcal_sol:g} kcal/sol. "
        else:
            message = f"Module operational. Power change {outcome.power_delta_kw} kW. "
        message += ", ".join(item.rstrip(".") for item in outcome.physics_evidence) + "."
        if outcome.required_fixes:
            message += " " + outcome.required_fixes[0]
    elif tools.plan:
        plan = tools.plan
        message = (f"Reachable site at {plan.best_site} m. Route length {plan.total_distance_m:g} m "
                   f"with an estimated {plan.estimated_battery_pct:g}% battery cost.")
    else:
        result = tools.trace[-1].result
        if isinstance(result, BaseTelemetry):
            message = (f"Net power {result.net_power_kw:g} kW and water {result.water_l_sol:g} L/sol. "
                       f"Bottlenecks include {', '.join(result.bottlenecks) or 'none'}.")
        else:
            message = (f"Solar flux is {p.solar_flux_wm2:g} W/m². "
                       f"Hazards include {', '.join(p.surface_hazards) or 'none'}.")
    narration = f"{tools.world.display_name}. {message} {ambient}"
    if outcome and not failure and "RADIATION_LETHAL" in tools.state.resources.bottlenecks:
        narration += " Radiation remains lethal for unshielded exposure."
    if p.estimated_fields:
        narration += " Estimated fields include " + ", ".join(p.estimated_fields) + "."
    fields = dict(state=tools.state, narration=narration, scout_plan=tools.plan, tool_calls=tools.trace,
                  guardrail_applied=failure is not None,
                  llm_mode="DETERMINISTIC_FALLBACK" if fallback else "LLM_TOOL_CALL")
    return ActionResponse(**fields, outcome=outcome) if outcome else AgentResponse(**fields)
