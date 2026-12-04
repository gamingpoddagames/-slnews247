"""Urgent editorial scheduling: source-verified weather and breaking news first."""
import re
OFFICIAL_WEATHER_SOURCE='Sri Lanka Meteorology Warnings (Sinhala)'
OFFICIAL_WEATHER_FEED='https://was.meteo.gov.lk/cap/si/rss.xml'
WEATHER=('කාලගුණ','වැසි','වර්ෂා','අකුණු','සුළං','සුලං','ගංවතුර','නාය','සුළි','මුහුද රළු','උණුසුම් කාලගුණ','weather','rainfall','thunderstorm','cyclone','flood','landslide')
URGENT=('උණුසුම් පුවත්','උණුසුම් පුවත','හදිසි','දැන් ලැබුණු','දැන් ලැබුන','මේ මොහොතේ','අනතුරු ඇඟවී','රතු නිවේදන','breaking','urgent','evacuation','emergency')
def tier(article):
    if article.get('source')==OFFICIAL_WEATHER_SOURCE:
        return 0
    title=str(article.get('title_si','')).casefold()
    if article.get('urgent_reviewed') is True or any(x in title for x in URGENT):
        return 1
    if any(x in title for x in WEATHER):
        return 2
    return 3

def order_key(article):
    # Urgent updates newest first; ordinary backlog oldest first.
    p=tier(article)
    stamp=article.get('published',0)
    return p,(-stamp if p<3 else stamp),str(article.get('id',''))

def ordered(articles):
    return sorted(articles,key=order_key)

def queue_order(items):
    return sorted(items,key=lambda pair:order_key(pair[1].get('article',{})))

def still_eligible(article,now,normal_age,backlog_age):
    age=now-article.get('published',0)
    # Old warnings and breaking alerts must not be presented as current.
    return 0<=age<=(normal_age if tier(article)<3 else backlog_age)
