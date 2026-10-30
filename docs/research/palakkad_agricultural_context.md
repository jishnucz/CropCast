# Palakkad Agricultural Context

**Date:** 2026-10-30  
**Status:** Compiled from project data and published sources  
**Caveat:** Local validation recommended before publication

---

## 1. District Overview

**Palakkad (Palghat)** is Kerala's largest rice-producing district, known as the "Granary of Kerala."

| Attribute | Value | Source |
|-----------|-------|--------|
| District area | ~4,480 km² | Kerala Land Use Board |
| Rice cultivation area | ~80,000-100,000 ha (varies by season) | Kerala Dept. of Agriculture |
| Major crop | Rice (paddy) | Project assumption verified |
| Climate type | Tropical monsoon | IMD classification |
| Elevation range | ~50-2,500 m (plains to Western Ghats) | Project data |

---

## 2. Rice Cultivation Seasons

From `data/palakkad_rice_stage_calendar.csv`:

| Season | Malayalam | Sowing Period | Harvest Period | Characteristics |
|--------|-----------|---------------|----------------|-----------------|
| Virippu | വിരിപ്പ് | June (DOY 152) | Oct-Nov | Southwest monsoon, rainfed + irrigated |
| Mundakan | മുണ്ടകൻ | October (DOY 274) | Jan-Feb | Northeast monsoon, irrigated + rainfed |
| Puncha | പുഞ്ച | Dec-Jan | Mar-Apr | Summer, fully irrigated |

**Notes from project data:**
- The calendar uses 110-day duration (medium-duration varieties)
- Virippu starts around June 1 (DOY 152)
- Mundakan starts around October 1 (DOY 274)
- Puncha is not explicitly modeled (irrigation-dependent)

---

## 3. Taluk-Level Characteristics

From `data/palakkad_taluk_crop_map.csv` (12 locations after Sreekrishnapuram removed):

| Taluk | Agro-Zone | Rainfall (mm) | Soil Type | Irrigation |
|-------|-----------|---------------|-----------|------------|
| Palakkad | Midland | 2,100 | Laterite, Alluvial | Canal (Malampuzha) |
| Chittur | Plains | 1,800 | Black Cotton | Canal + Borewell |
| Alathur | Midland | 2,300 | Laterite | Tanks + Wells |
| Kollengode | Highland Transition | 2,800 | Forest Loam | Rainfed + Wells |
| Nenmara | Highland | 3,200 | Forest Loam, Laterite | Streams + Wells |
| Ottapalam | Lowland | 2,500 | Alluvial, Sandy | Bharathapuzha River |
| Mannarkad | Highland | 3,500 | Forest Loam | Rainfed |
| Attappadi | Rainshadow Highland | 1,200 | Degraded Forest, Rocky | Rainfed (drought-prone) |
| Pattambi | Lowland | 2,600 | Alluvial | Canal + River |
| Thrithala | Lowland | 2,700 | Alluvial, Coastal | Canal + Wells |
| Kuzhalmannam | Midland | 2,200 | Laterite | Wells + Tanks |
| Malampuzha | Midland-Highland | 2,000 | Red Loam, Laterite | Malampuzha Dam |

**Key observations:**
- Rainfall varies 3x (1,200-3,500 mm) across the district
- Attappadi is drought-prone (rain shadow behind Western Ghats)
- Highland areas (Mannarkad, Nenmara) receive most rainfall
- Plains (Chittur) have black cotton soil with different drainage

---

## 4. Rice Growth Stages

From `data/palakkad_rice_stage_calendar.csv`:

| Stage | Days from Sowing | Duration | Sensitivity | Critical Variable |
|-------|------------------|----------|-------------|-------------------|
| Germination | 1-15 | 15 days | Medium | Soil Moisture |
| Vegetative | 16-50 | 35 days | Low | Temperature |
| Flowering | 51-75 | 25 days | **High** | Temperature |
| Grain Filling | 76-100 | 25 days | **High** | Soil Moisture |
| Maturity | 101-110 | 10 days | Low | Rainfall |

**Note:** These durations are for medium-duration varieties (110 days). Short-duration varieties (90-100 days) have compressed vegetative and grain-filling periods.

---

## 5. Weather Thresholds

From `data/palakkad_crop_stress_thresholds.csv` and `rice_practices.csv`:

### 5.1 Temperature Thresholds

| Stage | Variable | Optimal Range | Stress Threshold | Source |
|-------|----------|---------------|------------------|--------|
| Germination | Air Temp | 20-32°C | >35°C | CSV (needs citation) |
| Vegetative | Air Temp | 22-33°C | >36°C | CSV |
| Flowering | Air Temp | 22-32°C | **>35°C** | Jagadish et al. 2007 |

**Scientific basis:** Rice flowering (anthesis) occurs in the morning. At temperatures ≥35°C, pollen viability drops sharply, causing spikelet sterility. This is the most robust threshold in the system.

### 5.2 Rainfall Thresholds

| Event | Threshold | Source | Justification |
|-------|-----------|--------|---------------|
| Moderate rain | 35.5 mm/day | IMD | "Moderate" category |
| Heavy rain | 64.5 mm/day | IMD | "Heavy" category |
| Dry day | <1 mm/day | Standard | Negligible precipitation |

**Note:** These are meteorological definitions, not crop-damage thresholds. A 35 mm rain event may or may not cause crop damage depending on:
- Drainage capacity
- Current crop stage
- Field water level
- Duration of waterlogging

---

## 6. Irrigation Infrastructure

### 6.1 Major Sources

| Source | Coverage | Notes |
|--------|----------|-------|
| Malampuzha Dam | Palakkad, Malampuzha taluks | Main reservoir |
| Bharathapuzha River | Ottapalam, Pattambi, Thrithala | Seasonal flow |
| Canal network | Chittur, Alathur | From dams |
| Tanks (ponds) | Scattered | Traditional, recharged by monsoon |
| Wells/borewells | All areas | Groundwater |

### 6.2 Irrigation Dependence by Season

| Season | Irrigation Dependence |
|--------|----------------------|
| Virippu | Low-Medium (monsoon provides most water) |
| Mundakan | Medium (late-season irrigation needed) |
| Puncha | High (fully irrigated) |

---

## 7. Pest and Disease Context

From `data/rice_practices.csv`:

### 7.1 Major Pests

| Pest | Malayalam | Peak Stage | Favoring Conditions |
|------|-----------|------------|---------------------|
| Brown plant hopper (BPH) | കളപ്പുഴു | Flowering-Maturity | Warm humid, dense planting, high N |
| Stem borer | തണ്ടുതുരപ്പൻ | Vegetative-Flowering | Year-round |
| Leaf folder | ഇലചുരുട്ടി | Vegetative-Flowering | Shaded, high N |
| Rice bug (gundhi bug) | ഗന്ധി പ്രാണി | Flowering-Grain fill | Grassy bunds |
| Gall midge | - | Vegetative | Rainy season |

### 7.2 Major Diseases

| Disease | Peak Stage | Favoring Conditions |
|---------|------------|---------------------|
| Blast | Vegetative-Flowering | Cool nights, humid, high N |
| Sheath blight | Vegetative-Grain fill | Dense canopy, humid |
| Bacterial blight | Vegetative-Flowering | Wind-driven rain, floods |
| Brown spot | All stages | Nutrient deficiency, water stress |

**Note:** The project includes KAU-recommended control measures in `rice_practices.csv`. All recommendations defer to "Krishi Bhavan advice" for specific products.

---

## 8. Monsoon Patterns

### 8.1 Southwest Monsoon (June-September)

- Primary source of rainfall for Virippu
- Onset: Typically early June
- Peak: July-August
- Risk: Heavy rain events, waterlogging

### 8.2 Northeast Monsoon (October-November)

- Important for Mundakan
- Less predictable than southwest
- Risk: Heavy rain near maturity

### 8.3 Pre-Monsoon (March-May)

- Hot and dry
- Heat stress risk for late Puncha
- Limited rice cultivation

---

## 9. Socioeconomic Context (Incomplete)

The following would strengthen the study but are not in the current data:

| Factor | Relevance | Data Status |
|--------|-----------|-------------|
| Average farm size | Affects decision scale | Not in project |
| Farmer age/education | Affects app usability | Not in project |
| Smartphone penetration | Affects delivery method | Not in project |
| Labor availability | Affects response capacity | Not in project |
| Insurance coverage | Affects risk tolerance | Not in project |

---

## 10. Data Sources and Gaps

### 10.1 Sources Used

| Source | What It Provides | Reliability |
|--------|------------------|-------------|
| KAU Package of Practices 2016 | Crop management, pest/disease control | High (official) |
| IRRI Rice Knowledge Bank | General rice science | High (international) |
| IMD | Weather thresholds | High (official) |
| Open-Meteo | Forecast data | Medium (aggregator) |
| ERA5 | Verification reference | High (reanalysis) |

### 10.2 Critical Gaps

1. **Local variety information**: The calendar assumes 110-day varieties. Shorter varieties (Uma, Jyothi, Aiswarya) have different phenology.

2. **Drainage capacity data**: Heavy rain impact depends on field drainage, which varies by soil type and topography.

3. **Irrigation schedule data**: When canal water is available affects supplementary irrigation decisions.

4. **Local weather station data**: ERA5 is reanalysis; IMD station data would provide independent validation.

5. **Farmer decision-making data**: How farmers currently receive and use weather information.

---

## 11. Recommendations for Strengthening

### 11.1 Data Collection Priorities

1. **Variety-specific calendars**: Collect actual sowing dates and growth durations for common varieties
2. **Taluk-level thresholds**: Different soil types may warrant different rainfall thresholds
3. **Irrigation scheduling**: When is canal water typically released?
4. **Farmer survey**: Decision-making habits, information sources

### 11.2 Expert Validation

Contact for validation:
- KAU College of Agriculture, Vellanikkara
- Regional Agricultural Research Station (RARS), Pattambi
- Krishi Vigyan Kendra (KVK), Palakkad
- District Agriculture Officer, Palakkad

### 11.3 Limitations to State

In any publication, acknowledge:
1. Calendar is generic (110-day variety)
2. Thresholds are from literature, not local calibration
3. Soil/drainage variability within taluks is not modeled
4. Farmer decision-making data is not available

---

## 12. Conclusion

The project has assembled reasonable baseline data for Palakkad paddy cultivation:
- Location coordinates and agro-zones are accurate
- Stage calendar matches general Kerala practice
- Thresholds are literature-based

However, local calibration and farmer validation are needed before claiming the system is tailored to Palakkad farmers' needs.
