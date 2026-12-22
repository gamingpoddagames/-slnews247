"""Preview-only Sri Lanka forecast from Open-Meteo; never invent warnings."""
import json
from urllib.request import urlopen
from urllib.parse import urlencode
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

def sinhala_number(value):
    n=round(value)
    if n<0: return "ඍණ "+sinhala_number(-n)
    small=["බිංදුව","එක","දෙක","තුන","හතර","පහ","හය","හත","අට","නවය","දහය","එකොළහ","දොළහ","දහතුන","දාහතර","පහළොව","දහසය","දාහත","දහඅට","දහනවය"]
    tens=["","","විස්ස","තිහ","හතළිහ","පනහ","හැට","හැත්තෑව","අසූව","අනූව"]
    stems=["","","විසි","තිස්","හතළිස්","පනස්","හැට","හැත්තෑ","අසූ","අනූ"]
    if n<20: return small[n]
    if n<100: return tens[n//10] if n%10==0 else stems[n//10]+small[n%10]
    if n<1000:
        prefix=["","සියය","දෙසිය","තුන්සිය","හාරසිය","පන්සිය","හයසිය","හත්සිය","අටසිය","නවසිය"][n//100]
        return prefix if n%100==0 else ("එකසිය" if n//100==1 else prefix)+" "+sinhala_number(n%100)
    raise ValueError("Forecast number outside supported range")

def main(output_path='output/weather-bulletin.mp4'):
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
    script=f"අද දිවයිනේ කාලගුණ අනාවැකිය අනුව උෂ්ණත්වය සෙල්සියස් අංශක {sinhala_number(low)} සිට {sinhala_number(high)} දක්වා පවතී. {wet[0]} ප්‍රදේශයේ වැසි ඇතිවීමේ සම්භාවිතාව සියයට {sinhala_number(wet[3])} කි. වැඩිම අපේක්ෂිත වර්ෂාපතනය {rain[0]} ප්‍රදේශයේ මිලිමීටර් {sinhala_number(rain[4])} කි. {wind[0]} ප්‍රදේශයේ උපරිම සුළං වේගය පැයට කිලෝමීටර් {sinhala_number(wind[5])} ක් ලෙස පුරෝකථනය කර ඇත. මෙම තත්ත්වයන් වෙනස් විය හැකි බැවින් නිල කාලගුණ අනතුරු ඇඟවීම් පිළිබඳ අවධානයෙන් සිටින්න. මේ එස් එල් නිවුස් කාලගුණ විකාශයයි."
    out=Path("output");out.mkdir(exist_ok=True)
    (out/"weather-analysis.json").write_text(json.dumps({"source":url,"retrieved":datetime.now(ZoneInfo("Asia/Colombo")).isoformat(),"cities":[c[0] for c in cities],"forecast":data},ensure_ascii=False,indent=2))
    from scripts.realistic_presenter_review import render_presenter
    render_presenter({"title_si":"දිවයිනේ කාලගුණ අනාවැකිය","link":"https://open-meteo.com/"},output_path,narration_override=script, weather_cards=[("",f"{round(low)}–{round(high)} °C",""),(wet[0],f"{round(wet[3])}%","වැසි සම්භාවිතාව"),(rain[0],f"{round(rain[4])} mm","වර්ෂාපතනය"),(wind[0],f"{round(wind[5])} km/h","උපරිම සුළං වේගය")])
def publish_scheduled(state, now, save):
    import hashlib
    from telegram import upload_video
    from facebook import upload_video_receipt
    from event_media_policy import write_receipt
    local=datetime.fromtimestamp(now,ZoneInfo("Asia/Colombo"))
    slot=next((h for h in (18,12,6) if h<=local.hour<h+2),None)
    if slot is None: return {"status":"outside_window"}
    ident=hashlib.sha256(f"weather:{local.date()}:{slot}".encode()).hexdigest()[:24]
    journal=state.setdefault("reels",{})
    if ident in journal: return {"status":"already_recorded"}
    path=Path("output/reels")/(ident+".mp4")
    path.parent.mkdir(parents=True,exist_ok=True)
    main(str(path))
    article={"id":ident,"title_si":"දිවයිනේ කාලගුණ අනාවැකිය","summary_si":"දිවයිනේ කාලගුණ අනාවැකිය සහ වැසි, උෂ්ණත්වය හා සුළං තත්ත්වය.","link":"https://open-meteo.com/","published":now}
    format_name="original_news_reel"
    write_receipt(str(path),ident,format_name,"")
    entry=journal[ident]={"article":article,"at":now,"format":format_name,"status":"upload_started","destinations":{}}
    save(state)
    caption="දිවයිනේ කාලගුණ අනාවැකිය | SL NEWS 24/7"
    for platform,uploader in (("telegram",upload_video),("facebook",upload_video_receipt)):
        entry["destinations"][platform]="unconfirmed"
        save(state)
        try:
            result=uploader(str(path),caption)
            ok=bool(result.get("id")) if isinstance(result,dict) and platform=="facebook" else bool(result)
        except Exception:
            ok=False
        entry["destinations"][platform]="accepted" if ok else "unconfirmed_or_failed"
        save(state)
    entry["status"]="delivered" if all(v=="accepted" for v in entry["destinations"].values()) else "delivery_needs_review"
    save(state)
    return {"status":entry["status"],"destinations":entry["destinations"]}

if __name__=="__main__": main()
