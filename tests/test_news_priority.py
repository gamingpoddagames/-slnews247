import unittest
from news_priority import ordered,queue_order,still_eligible,OFFICIAL_WEATHER_SOURCE,OFFICIAL_WEATHER_FEED
class PriorityTests(unittest.TestCase):
    def test_official_weather_then_breaking_then_weather_then_backlog(self):
        rows=[{'id':'new','title_si':'අයවැය','published':10},
              {'id':'old','title_si':'අයවැය','published':1},
              {'id':'weather','title_si':'තද වැසි','published':2},
              {'id':'breaking','title_si':'හදිසි පුවත','published':3},
              {'id':'official','title_si':'අකුණු','source':OFFICIAL_WEATHER_SOURCE,'published':4}]
        self.assertEqual([a['id'] for a in ordered(rows)],['official','breaking','weather','old','new'])
        self.assertEqual([a for a,_ in queue_order([(a['id'],{'article':a}) for a in rows])],['official','breaking','weather','old','new'])
        self.assertEqual(OFFICIAL_WEATHER_FEED,'https://was.meteo.gov.lk/cap/si/rss.xml')
    def test_backlog_without_republishing_stale_alert(self):
        self.assertTrue(still_eligible({'title_si':'අයවැය','published':1},50000,43200,172800))
        self.assertFalse(still_eligible({'title_si':'තද වැසි','published':1},50000,43200,172800))
        self.assertFalse(still_eligible({'title_si':'අයවැය','published':1},180000,43200,172800))
    def test_reviewed_urgent_story_has_priority(self):
        rows=[{'id':'ordinary','title_si':'සාමාන්‍ය පුවත','published':1},
              {'id':'urgent','title_si':'නිවේදනය','published':2,'urgent_reviewed':True}]
        self.assertEqual(ordered(rows)[0]['id'],'urgent')
