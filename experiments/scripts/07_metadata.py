"""Read only public, fixed bibliography records. No local dataset or code is transmitted."""
from common import *
import urllib.request,urllib.error
PUBLISHED={
 "ET22":"10.1145/3485447.3512217","VID23":"10.3390/s23052548",
 "NSA23":"10.1109/VTC2023-Fall60731.2023.10333518","QUIC23":"10.23919/TMA58422.2023.10199052",
 "MEGA24":"10.1109/ICNC59896.2024.10556189","GAV25":"10.1109/IEEEDATA.2025.3572868",
 "HW26":"10.1109/TNSM.2026.3666676"}
PREPRINTS={"L125":"10.48550/arXiv.2506.08655","BILC25":"10.48550/arXiv.2509.17495",
           "SPLIT26":"10.48550/arXiv.2611.06290"}
def query(key):
    cr=key in PUBLISHED
    doi={**PUBLISHED,**PREPRINTS}[key]
    endpoint=("https://api.crossref.org/works/" if cr else "https://api.datacite.org/dois/")+doi
    entry=dict(id=key,doi=doi,service="Crossref" if cr else "DataCite",url=endpoint,utc=now())
    try:
        req=urllib.request.Request(endpoint,headers={"User-Agent":"TrafficStudyMetadata/1.0","Accept":"application/json"})
        with urllib.request.urlopen(req,timeout=15) as response:
            doc=json.load(response)
        if cr:
            m=doc["message"]
            entry.update(registered=m["DOI"],title=m["title"][0],year=m["published"]["date-parts"][0][0],
                    venue=m.get("container-title",[""])[0],authors=[i.get("family","") for i in m.get("author",[])])
        else:
            m=doc["data"]["attributes"]
            entry.update(registered=m["doi"],title=m["titles"][0]["title"],year=m["publicationYear"],
                 venue=m.get("publisher",""),authors=[i.get("name","") for i in m.get("creators",[])])
        assert doi.casefold()==entry["registered"].casefold()
        entry.update(status="verified")
    except (urllib.error.URLError,TimeoutError,ConnectionError,OSError,ValueError,KeyError) as exc:
        entry.update(status="unavailable",reason=type(exc).__name__+" "+str(getattr(exc,"code","")))
    return entry
if __name__=="__main__":
    guard(7)
    keys=[*PUBLISHED,*PREPRINTS]
    # Sequential reads are independent of model training.
    rows=[query(k) for k in keys]
    for row in rows:print(row["id"],row.get("title",row.get("reason",""))[:110])
    if not any(r["status"]=="verified" for r in rows):
        raise RuntimeError("Unable to reach the public DOI registries")
    save(RESULTS/"doi_metadata.json",rows)
