import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from scripts.daily_news_review import eligible

class DailyNewsReviewTests(unittest.TestCase):
    def test_only_same_day_confirmed_reels(self):
        now=datetime(2026,12,4,19,30,tzinfo=ZoneInfo('Asia/Colombo'))
        ts=now.timestamp()
        def item(ident,published,receipt):
            return {'article':{'id':ident,'published':published,'title_si':'පුවත','link':'https://example.com/news'},'destinations':{'facebook':receipt}}
        ids=['a'*24,'b'*24,'c'*24]
        state={'reels':{ids[0]:item(ids[0],ts-60,'accepted'),ids[1]:item(ids[1],ts-86400,'accepted'),ids[2]:item(ids[2],ts-60,'failed')}}
        self.assertEqual([x[0] for x in eligible(state,now)],[ids[0]])
