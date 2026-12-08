import unittest,json,re
from pathlib import Path
from urllib.parse import urlparse
R=Path(__file__).resolve().parent.parent
class Tests(unittest.TestCase):
 def test_structure(self):
  data=json.loads((R/'data.json').read_text());self.assertEqual(len(data),51);self.assertEqual([x['id'] for x in data],list(range(1,52)));self.assertEqual({x['group'] for x in data},set(range(1,8)))
  for x in data:
   self.assertTrue(all(x.get(k) for k in ('name','url','description','limits','solutions')));self.assertIn(urlparse(x['url']).scheme,('http','https'))
 def test_embedded(self):
  s=(R/'index.html').read_text();self.assertEqual(json.loads(re.search(r'const DATA=(.*?);\nconst GROUPS=',s,re.S).group(1)),json.loads((R/'data.json').read_text()))
if __name__=='__main__':unittest.main()
