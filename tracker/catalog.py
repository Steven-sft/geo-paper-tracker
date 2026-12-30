"""ISSNs matched against the OpenAlex sources directory. Blank subject means keyword screening."""
GROUPS = {
    "elsevier": "Elsevier", "arxiv": "arXiv", "nature": "Nature 系列", "ieee": "IEEE",
    "taylor": "Taylor & Francis", "wiley": "Wiley / AGU", "springer": "Springer",
    "copernicus": "Copernicus / ISPRS", "mdpi": "MDPI", "china": "中文与国内期刊",
    "science": "Science / PNAS", "sage": "SAGE", "frontiers": "Frontiers",
    "iop": "IOP", "acm": "ACM", "ams": "AMS", "other": "其他出版来源",
    "earth": "EarthArXiv", "ess": "ESS Open Archive", "egu": "EGUsphere",
    "square": "Research Square", "biorxiv": "bioRxiv / medRxiv"
}
CORE = ("cities", "geo", "human", "comm")
PREPRINTS = {"arxiv", "earth", "ess", "egu", "square", "biorxiv"}
# Publisher, optional subject, ISSN. Grouping by subject enables articles with no open abstract.
CATALOG = {}
def register(group, subject, identifiers):
    for issn in identifiers.split():
        assert issn not in CATALOG
        CATALOG[issn] = (group, subject)


register("elsevier", "测绘遥感", "0034-4257 0924-2716 0303-2434 2352-9385")
register("elsevier", "GIS", "0198-9715 0143-6228 0098-3004")
register("elsevier", "城市与人地", "0264-2751 0169-2046 0197-3975 0264-8377 2210-6707 0966-6923 2212-0955 1618-8667")
register("elsevier", "地球科学", "0022-1694 0012-8252 0012-821X 0169-555X 0169-8095 0168-1923 0341-8162 0016-7061 0921-8181 0277-3791 0025-3227 1001-6279")
register("elsevier", "", "1364-8152 1470-160X 0301-4797 0308-521X 0968-090X 0965-8564 1361-9209 2212-4209 1462-9011 2095-9273 0048-9697")
register("ieee", "测绘遥感", "0196-2892 1545-598X 1939-1404")
register("ieee", "", "1524-9050")
register("taylor", "测绘遥感", "0143-1161 1548-1603 1010-6049 1947-5705")
register("taylor", "GIS", "1365-8816 1753-8947 1009-5020 1744-5647 1523-0406 2096-4471")
register("taylor", "城市与人地", "0272-3638 2469-4452 0033-0124")
register("mdpi", "测绘遥感", "2072-4292")
register("mdpi", "GIS", "2220-9964 2673-7086")
register("mdpi", "", "2073-445X 2073-4441 2076-3263")
register("wiley", "GIS", "1361-1682")
register("wiley", "空间分析", "0016-7363")
register("wiley", "测绘遥感", "0031-868X")
register("wiley", "地球科学", "0094-8276 2169-8996 2169-9356 2169-9003 2169-9275 1942-2466 2333-5084 0043-1397 8755-1209 2328-4277 1099-1085")
register("wiley", "城市与人地", "0309-1317 1745-5871 1475-4762")
register("springer", "测绘遥感", "0949-7714 1080-5370 1866-9298")
register("springer", "GIS", "1384-6175 1435-5930 1009-637X")
register("springer", "地球科学", "1866-6280 0921-030X 0930-7575 1612-510X 1674-7313 2095-0055")
register("nature", "地球科学", "1758-678X 2662-4435 2662-138X 2731-6084")
register("nature", "", "0028-0836 2398-9629 2052-4463 2522-5839 2662-1355 2662-8457 2055-0278 2662-9992")
register("copernicus", "测绘遥感", "2194-9034 2196-6346")
register("science", "", "0036-8075 2375-2548 0027-8424 2752-6542")
register("ams", "地球科学", "0894-8755 0022-4928 0882-8156 1525-755X")
register("sage", "城市与人地", "0042-0980 2399-8083 0309-1325")
register("iop", "", "1748-9326 2515-7620 2634-4505")
register("acm", "空间分析", "2374-0353")
register("frontiers", "地球科学", "2296-6463 2624-9553")
register("frontiers", "", "2296-7745")
register("other", "测绘遥感", "1931-3195 0099-1112 2097-0064")
register("china", "测绘遥感", "1671-8860 1007-4619 2096-1650")
register("china", "GIS", "1560-8999 1007-6301 0375-5444 1000-0690")
register("china", "地球科学", "1674-7240 1001-7410 1000-2383 1007-7588")
register("china", "", "1000-0933 2095-5138")

ALIASES = {"1671-8860": "武汉大学学报（信息科学版）", "1007-4619": "遥感学报",
           "1560-8999": "地球信息科学学报", "1000-2383": "地球科学", "1674-7240": "中国科学·地球科学",
           "1000-0933": "生态学报", "2194-9034": "ISPRS Archives", "2196-6346": "ISPRS Annals"}
REPOSITORIES = {
    "S4306402614": "earth", "S4306401273": "earth", "S7407153860": "ess",
    "S4306525896": "square", "S4306525895": "square"
}
