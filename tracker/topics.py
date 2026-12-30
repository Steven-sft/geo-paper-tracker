"""Inspectable English metadata rules. Do not use bare 'spatial' or 'mapping'."""
import re

JOURNALS = {
    "cities": ("Nature Cities", "2731-9997", "s44284"),
    "geo": ("Nature Geoscience", "1752-0908", "s41561"),
    "human": ("Nature Human Behaviour", "2397-3374", "s41562"),
    "comm": ("Nature Communications", "2041-1723", "s41467"),
}
PATTERNS = {
    "GIS": r"GIS|geographic information systems?|geospatial|georeferenc\w*|geoai|openstreetmap|land[- ](?:use|cover)|road networks?|historical maps|park accessibility|geographic data|landscape connectivity|built environment|impervious surface\w*|digital elevation models?|spatial planning",
    "测绘遥感": r"remote[- ]sens\w*|earth observation|satellite(?! cells?| DNAs?| repeats?| RNA| glia\w*)[ -](?:based|observ\w*|imag\w*|retriev\w*|derived|data|measurements?|records?|monitoring|products?|estimates?|altimetry)|landsat\w*|modis|sentinel[- ]?[1235]\w*|insar|geodes\w*|photogrammetr\w*|lidar|GNSS|GPS trajector\w*|synthetic aperture radar|airborne laser scanning|nighttime lights?|point cloud\w*|aerial imagery|drone imagery|UAVs?|GRACE-FO",
    "空间分析": r"spatial (?:autocorrelation|econometrics|inequality|disparities|regression|spillovers?|interpolation|accessibility|statistics|clustering of cities)|spatially explicit|geograph\w* (?:disparit\w*|distribution|inequalit\w*|variat\w*|pattern\w*|alignment)|spatiotemporal (?:patterns?|dynamics|variation|distribution) of (?:urban|global|regional|climate|rainfall)|geographically|spatial lag|population density|kriging|travel time|urban expansion|continental migration|kernel density estimation|distance to the park|across (?:cities|counties|regions|neighbou?rhoods)|gridded (?:data\w*|population|maps?)",
    "城市与人地": r"urban(?:i[sz]ation|i[sz]ing)?|cities|suburban|rural areas|human mobility|human migration|continental migration|residential segregation|public transit|commuting|walkability|public transport\w*|transport networks?|urban-rural|greenspaces?|green spaces?|housing prices?|transport infrastructure|human settlement\w*|climate migration|built environment|population displacement|park accessibility",
    "地球科学": r"climat\w*|global warming|extreme (?:heat|rainfall|precipitation|temperature\w*|weather)|monsoon\w*|permafrost|droughts?|flood\w*|hurricanes?|tropical (?:cyclones?|deep convection)|typhoons?|glaci\w+|snowpack|ice (?:sheet\w*|core\w*|shel\w+)|hydrolog\w*|watersheds?|river\w*|groundwater|aquifer\w*|soil moisture|dams|runoff|water scarcity|surface water|freshwater lakes?|tectonic\w*|subduction|mantle convection|earthquake\w*|volcani\w*|earth system|seismic\w*|sediment\w*|ocean(?:s|ic|ography|ographic)?|sea[- ](?:level|surface|ice)|coastal|marine (?:heatwaves?|carbon|ecosystem\w*|environment\w*|biogeochemistry)|landslide\w*|wildfires?|forest(?:s|ation)?|deforestation|vegetation|carbon (?:flux\w*|sink\w*|budget\w*|emissions?|sequestration)|biodiversity loss|desertification|atmospheric (?:circulation|co2|carbon|methane|aerosol\w*|emission\w*|microplastic\w*)|heatwaves?|air pollution|surface nitrogen dioxide|land degradation|greenhouse gas\w*|peatlands?|soil erosion|reforestation|terrestrial ecosystems?|carbon storage|coral reefs?|antarctic\w*|arctic|greenland|sea-level rise|geophysic\w*",
}
PATTERNS["GIS"] += r"|geoinformatics|cartograph\w*|GIScience|geocoding|spatial data infrastructure|geographic information science|地图制图|地理信息系统"
PATTERNS["测绘遥感"] += r"|SAR imagery|satellite images?|hyperspectral imag\w*|satellite altimetry|synthetic aperture radar|terrestrial laser scanning|Earth foundation models?|遥感|测绘|大地测量"
PATTERNS["空间分析"] += r"|spatial analysis|geographically weighted regression|spatio[- ]temporal forecasting|mobility patterns|空间分析"
PATTERNS["地球科学"] += r"|hydrology|geoscience\w*|rock glacier\w*|geological map\w*|海平面|气候变化"
RULES = {tag: re.compile(r"\b(?:" + rule + r")\b", re.I) for tag, rule in PATTERNS.items()}
INCIDENTAL = re.compile(
    r"\b(?:microbiome plasticity|lithium extraction|phased arrays?|magnetoelectric antennas?|"
    r"polyamide films?|optical phased|protein engineering|graph-based data-driven discovery|"
    r"polyampholyte|differential pre-invasion|enzymatic defluorination|nanofiltration|"
    r"bacterium|electrosynthesis|photonic devices?|polymer membranes?)\b", re.I)


def classify(p):
    title = p["title"]
    abstract = p.get("_abstract", "")
    reasons = {}
    for tag, rule in RULES.items():
        hit = rule.search(title) or rule.search(abstract)
        if hit:
            reasons[tag] = hit.group()
    if p["journal"] == "cities":
        reasons.setdefault("城市与人地", "Nature Cities")
    if p["journal"] == "geo":
        reasons.setdefault("地球科学", "Nature Geoscience")
    if p.get("subject") in RULES:
        reasons.setdefault(p["subject"], p.get("venue") or p["subject"])
    if not p.get("subject") and re.search(r"(?i)\b(single.cell|histopatholog\w*|transcriptom\w*|tumou?rs?|cancer|glioma|pathology|brain tissue|in vitro|histolog\w*)\b",title):
        if not any(RULES[tag].search(title) for tag in ("GIS","测绘遥感","城市与人地","地球科学")):
            reasons.clear()
    if not p.get("subject") and list(reasons) == ["空间分析"]:
        if reasons["空间分析"].lower() in {"spatial analysis", "geographically", "travel time", "kernel density estimation"}:
            if not re.search(r"(?i)\b(geograph\w*|regional|cities|provinces?|county|counties|neighbou?rhoods?|districts?|landscape|precincts?|geospatial|metropolitan|spatial data|pollution|maps?)\b", title + " " + abstract):
                reasons.clear()
    if p["journal"] == "comm" and INCIDENTAL.search(title) and not any(r.search(title) for r in RULES.values()):
        reasons.clear()
    if re.match(r"(?i)^(?:author |publisher )?(?:correction|retraction|editorial expression of concern|addendum)\b", title):
        reasons.clear()
        p["notice"] = True
    p["tags"] = list(reasons)
    p["matches"] = list(dict.fromkeys(reasons.values()))
