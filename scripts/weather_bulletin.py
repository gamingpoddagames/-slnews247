"""Preview-only Sri Lanka forecast from Open-Meteo; never invent warnings."""
import json
from urllib.request import urlopen
from urllib.parse import urlencode
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

def main():
    cities=[("කොළඹ",6.927,79.861),("මහනුවර",7.29,80.63),("යාපනය",9.66,80.01),("ගාල්ල",6.03,80.22),("ත්‍රිකුණාමලය",8.59,81.22),("අනුරාධපුරය",8.31,80.40),("බදුල්ල",6.99,81.06),("රත්නපුරය",6.68,80.40),("මොනරාගල",6.87,81.35)]
    url="https://api.open-meteo.com/v1/forecast?"+urlencode({"latitude":",".join(str(c[1]) for c in cities),"longitude":",".join(str(c[2]) for c in cities),"daily":"temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,wind_speed_10m_max","timezone":"Asia/Colombo","forecast_days":2})
    with urlopen(url,timeout=30) as response: data=json.load(response)
    if len(data)!=len(cities): raise ValueError("Incomplete forecast")
    rows=[]
    for city,record in zip(cities,data):
        d=record["daily"]
        rows.append((city[0],d["temperature_2m_min"][0],d["temperature_2m_max"][0],d["precipitation_probability_max"][0],d["precipitation_sum"][0],d["wind_speed_10m_max"][0]))
    if any(v is None for row in rows for v in row): raise ValueError("Missing forecast values")
    wet=max(rows,key=lambda x:x[3]); rain=max(rows,key=lambda x:x[4]); wind=max(rows,key=lambda x:x[5])
    low=min(x[1] for x in rows); high=max(x[2] for x in rows)
    script=f"අද දිවයිනේ තෝරාගත් නගර නවයක කාලගුණ අනාවැකිය අනුව උෂ්ණත්වය සෙල්සියස් අංශක {round(low)} සිට {round(high)} දක්වා පවතී. {wet[0]} ප්‍රදේශයේ වැසි ඇතිවීමේ සම්භාවිතාව සියයට {round(wet[3])} කි. වැඩිම අපේක්ෂිත වර්ෂාපතනය {rain[0]} ප්‍රදේශයේ මිලිමීටර් {round(rain[4])} කි. {wind[0]} ප්‍රදේශයේ උපරිම සුළං වේගය පැයට කිලෝමීටර් {round(wind[5])} ක් ලෙස පුරෝකථනය කර ඇත. මෙය කාලගුණ ආකෘති අනාවැකියකි. නිල අනතුරු ඇඟවීම් සඳහා කාලගුණ විද්‍යා දෙපාර්තමේන්තුව වෙත යොමු වන්න."
    out=Path("output");out.mkdir(exist_ok=True)
    (out/"weather-analysis.json").write_text(json.dumps({"source":url,"retrieved":datetime.now(ZoneInfo("Asia/Colombo")).isoformat(),"cities":[c[0] for c in cities],"forecast":data},ensure_ascii=False,indent=2))
    from scripts.realistic_presenter_review import render_presenter
    render_presenter({"title_si":"දිවයිනේ කාලගුණ අනාවැකිය","link":"https://open-meteo.com/"},"output/weather-bulletin.mp4",narration_override=script)
if __name__=="__main__": main()
