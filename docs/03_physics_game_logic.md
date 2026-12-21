# 03. Deterministic Python Physics Engine & Game Logic Specification

All survivability calculations MUST be deterministic, unit-tested, and executed exclusively in Python (`backend/app/physics/`). Zero hardcoded narrative guesses.

## 1. Core Physical Equations

### 1.1 Water Phase & Open-Air Liquid Viability
Uses the **Clausius–Clapeyron** boiling-point approximation relative to water's triple point ($P_{\text{triple}} = 0.00604\text{ atm}$, $T_{\text{triple}} = 273.16\text{ K}$):
- If `pressure_atm < 0.00604`: liquid water CANNOT exist at any temperature (sublimates directly from ice to vapor). Status = `SUBLIMATION_ZONE`.
- Otherwise, approximate boiling temperature $T_{\text{boil}}$ (in Kelvin):
  $$T_{\text{boil}} = \left(\frac{1}{373.15} - \frac{R}{\Delta H_{\text{vap}}} \ln(P_{\text{atm}})\right)^{-1}$$
  where $R = 8.314\text{ J/(mol}\cdot\text{K)}$ and $\Delta H_{\text{vap}} = 40650\text{ J/mol}$.
- Open-air liquid water is viable ONLY if `pressure_atm >= 0.00604` AND `273.16 <= temp_k <= T_boil`.

### 1.2 Solar Power Output (kW)
For a solar array of area $A$ (default $40\text{ m}^2$), cell efficiency $\eta = 0.28$, atmospheric optical transmission $\tau \in [0.01, 1.0]$ (e.g., Moon `1.0`, Mars `0.70`, Titan `0.02`, Venus 50 km `0.65`, Venus 0 km `0.03`), and daytime duty factor $f_{\text{day}}$ (default `0.5`, penalized if `day_length_hours > 100` without battery storage):
$$P_{\text{solar, kW}} = \frac{F_{\text{solar}} \cdot A \cdot \eta \cdot \tau \cdot f_{\text{day}}}{1000}$$

### 1.3 Thermal Heating Load for a Pressurized Habitat (kW)
Maintains internal temperature $T_{\text{in}} = 294\text{ K}$ ($21^\circ\text{C}$) for a dome of surface area $A_{\text{dome}} = 120\text{ m}^2$ with multi-layer aerogel insulation ($U_{\text{eff}} = 0.18\text{ W/(m}^2\cdot\text{K)}$ in atmosphere; radiative loss dominates in vacuum):
- **Convective/Conductive loss (when `pressure_atm >= 0.01`):**
  $$Q_{\text{cond}} = U_{\text{eff}} \cdot A_{\text{dome}} \cdot \max(0, T_{\text{in}} - T_{\text{ext}}) \cdot (1 + 0.35 \cdot \ln(1 + P_{\text{atm}}))$$
- **Radiative loss (all worlds, emissivity $\epsilon = 0.08$ for MLI foil, $\sigma = 5.67 \times 10^{-8}\text{ W m}^{-2}\text{K}^{-4}$):**
  $$Q_{\text{rad}} = \epsilon \cdot \sigma \cdot A_{\text{dome}} \cdot \max(0, T_{\text{in}}^4 - T_{\text{ext}}^4)$$
- **Cooling load (when $T_{\text{ext}} > 305\text{ K}$):**
  $$Q_{\text{cool}} = 2.5 \cdot U_{\text{eff}} \cdot A_{\text{dome}} \cdot (T_{\text{ext}} - T_{\text{in}})$$
- Total thermal power required (kW): `thermal_kw = (Q_cond + Q_rad + Q_cool) / 1000.0`.
- **Structural Thermal/Pressure Limit:** Standard rover/habitat fails immediately (`CRUSHED_OR_MELTED`) if `pressure_atm > 15.0` OR `temp_mean_k > 420.0` (e.g., Venus surface `92 atm / 737 K`).

### 1.4 Radiation Dose & Shielding
Unshielded biological survival requires effective dose `<= 0.5 mSv/day` for long-term crop health and crew safety:
- Baseline dome aluminum skin attenuates `35%`.
- Adding `REGOLITH_SHIELDING` (or lava-tube/ice-burying) attenuates `85%`.
- Europa surface (`~5,400 mSv/day` trapped Jovian radiation) is lethal to unshielded electronics/plants within hours; requires subsurface ice shielding (`ICE_SHELTER`).

## 2. Curated Solar System Presets (`backend/app/data/curated_worlds.json`)

| World | Mode | Gravity (`m/s²`) | Pressure (`atm`) | Mean Temp (`K`) | Solar Flux (`W/m²`) | Atmosphere | Key Engineering Puzzle |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Mars** | `SURFACE` | `3.721` | `0.0063` | `210` | `586` | 95% CO₂ | Pressurized dome + **Perchlorate Soil Scrubber** (or hydroponics) + Subsurface Ice Drill; solar works well. |
| **The Moon** | `SURFACE` | `1.62` | `0.0` | `220` (100–390) | `1361` | Vacuum | Extreme 14-Earth-day lunar night (354 hr); solar alone fails at night → requires **Nuclear RTG** or massive battery + **Regolith Radiation Shield**. |
| **Titan** | `SURFACE` | `1.352` | `1.45` | `94` | `15` | 95% N₂, 5% CH₄ | Thick pressure (no pressure explosion risk!) but super-cold (`-179°C`) & dim haze (`τ=0.02`). Solar is useless → requires **Nuclear RTG** + **Super-Insulation** + methane-ice melting. |
| **Venus** | `SURFACE` | `8.87` | `92.0` | `737` | `2601` (`τ=0.03`) | 96.5% CO₂ | **Guaranteed Surface Failure** (rover crushed/melted in minutes). Prompts player to switch to **50 km Cloud Deck**. |
| **Venus** | `CLOUD_DECK` | `8.72` | `1.0` | `325` | `2601` (`τ=0.65`) | CO₂ + H₂SO₄ mist | Earth-like pressure & temp! Requires **Aerostat Buoyancy Platform** + **PTFE Acid-Proof Coating**. Solar works great. |
| **Europa** | `SURFACE` | `1.315` | `1e-12` | `102` | `50.5` | Trace O₂ | Abundant water ice, but lethal Jovian radiation (`5400 mSv/day`) & weak sun → requires **Nuclear RTG** + **Subsurface Ice Drill/Shelter**. |
| **Jupiter / Sun** | `SURFACE` | `24.79` / `274` | `>1000` | `>165` / `5778` | — | H₂ / Plasma | `surface_traversable = false`. Attempting landing triggers physical failure telemetry + switches to **Orbital Probe Mode**. |

## 3. Live NASA Exoplanet Compiler (`world_compiler.py`)
Queries NASA Exoplanet Archive TAP API (`https://exoplanetarchive.ipac.caltech.edu/TAP/sync`) from table `pscomppars`:

~~~sql
SELECT TOP 15 pl_name, hostname, sy_dist, pl_rade, pl_bmasse, pl_dens,
       pl_eqt, pl_insol, pl_orbper, st_teff, st_rad, st_spectype
FROM pscomppars
WHERE UPPER(pl_name) LIKE UPPER('%<sanitized_query>%')
ORDER BY pl_name ASC
~~~

**Deterministic Derivation Rules (Zero Speculation):**
1. **Body Classification:**
   - `pl_rade <= 1.75` (Earth radii) → `ROCKY_EXOPLANET` (`surface_traversable = true`).
   - `1.75 < pl_rade <= 3.5` → `SUB_NEPTUNE` (`surface_traversable = false`, deep volatile envelope — Orbital/Aerostat only).
   - `pl_rade > 3.5` → `GAS_GIANT` (`surface_traversable = false`).
2. **Surface Gravity:** $g = 9.80665 \cdot \frac{M_{\oplus}}{R_{\oplus}^2}$. If `pl_bmasse` is null, estimate via Chen–Kipping empirical rocky mass-radius relation ($M \approx R^{3.58}$ for $R < 1.5 R_\oplus$) and append `"gravity_ms2"` to `estimated_fields`.
3. **Solar Flux:** $F = 1361 \cdot \text{pl\_insol}$ (fallback via Stefan-Boltzmann if null).
4. **Equilibrium Temp & Atmospheric Assumption:** Use `pl_eqt` directly; since exoplanet surface pressures are largely unmeasured, assign conservative `0.1 atm` (thin CO₂/N₂ baseline) for rocky worlds within 180–350 K, `0.001 atm` for tidally stripped ultra-hot/tiny worlds, and ALWAYS list `"surface_pressure_atm"` and `"atmosphere_composition"` inside `estimated_fields` so the UI displays a transparent **"Model Estimate"** badge.
5. **Starlight Color (Wien's Law / Blackbody RGB):** Map `st_teff` to physically grounded sun tint (M-dwarf `<3800 K` → warm reddish-orange `#FF9E6D`; K-dwarf `3800–5200 K` → warm amber `#FFD1A3`; G-dwarf `5200–6000 K` → white `#FFF5E8`; F/A-star `>6000 K` → crisp blue-white `#D6E8FF`).

## 4. Buildable Modules & Biological Payloads (`catalog_items.json`)

### Structures (8 Core Modules)
| `item_id` | Category | Power Delta (`kW`) | Special Capability / Precondition |
| :--- | :--- | :--- | :--- |
| `solar_array` | Power | `+compute_solar()` | Fails on Titan/Europa/Venus surface; needs `battery_bank` on Moon |
| `nuclear_rtg` | Power | `+12.0` (constant) | Works everywhere; generates `+4.0 kW` waste heat bonus on cold worlds |
| `battery_bank` | Storage | `-0.2` | Bridges long planetary nights (`day_length_hours > 48`) |
| `pressurized_dome` | Habitat | `-thermal_kw` | Creates `1.0 atm, 294 K` interior; melts/crushes if `P > 15 atm` or `T > 420 K` |
| `aerostat_platform` | Habitat | `-1.5` | Required for `CLOUD_DECK` (Venus 50 km); includes PTFE acid shielding |
| `ice_drill` | Water | `-2.5` | Extracts liquid water (`+100 L/sol`) if `water_source` is `SUBSURFACE_ICE` or `SURFACE_ICE` |
| `regolith_scrubber` | Soil | `-1.5` | Washes toxic perchlorates from Martian regolith; also provides `+85%` radiation shielding when paired with dome |
| `hydroponic_bay` | Ag-Tech | `-3.0` | Closed-loop LED + nutrient system inside a dome; bypasses toxic soil completely |

### Crops & Bio-Payloads (4 Realistic Options)
| `item_id` | Min Interior Temp | Requires Dome? | Soil/Water Rule | Yield (`kcal/sol`) |
| :--- | :--- | :--- | :--- | :--- |
| `dwarf_potato` | `283 K` | Yes (unless open-air liquid water + `>0.2 atm`) | Fails in raw Martian regolith unless `regolith_scrubber` OR `hydroponic_bay` is active; needs water | `2400` |
| `spirulina_algae` | `288 K` | Yes (photobioreactor) | Highest O₂ & protein density; needs water + power; tolerates low light via LEDs | `1800` + `+O2` |
| `dwarf_wheat` | `285 K` | Yes | Needs high LED/solar light budget (`+2.0 kW`) + scrubbed soil or hydroponics | `2100` |
| `extremophile_lichen` | `253 K` | Optional (survives brief Mars-like exposure in dormant state, but needs liquid water to grow) | Educational payload: survives extreme cold/radiation without yielding human calories | `0` (Science Score) |

## 5. Mission Survival Scoring & Visual States
Every action updates the session's **Habitat Viability Score (0–100)**:
- `Power Balance >= 0 kW`: +25 pts
- `Pressurized & Thermal Stable Habitat`: +25 pts
- `Active Water Supply`: +20 pts
- `Radiation Shielded (<= 0.5 mSv/day)`: +15 pts
- `Active Growing Crop / Biomass`: +15 pts

**Visual State Enum emitted to Babylon.js:**
`OPERATIONAL` (glowing LEDs, green beacon) | `UNPOWERED` (dim lights, amber beacon) | `FROZEN` (frost shader tint, ice particles) | `CRUSHED_OR_MELTED` (collapsed/charred mesh, red hazard strobe) | `TOXIC_WILT` (browned/wilted crop mesh, chemical warning icon) | `RADIATION_DAMAGED` (static/flicker hazard).