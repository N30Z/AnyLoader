from curl_cffi import requests
from bs4 import BeautifulSoup
import re, json

url='https://filmo.to/movies/avatar-aufbruch-nach-pandora'
print('GET', url)
r=requests.get(url, impersonate='chrome120', timeout=12)
soup=BeautifulSoup(r.text,'html.parser')
chip=soup.select_one('[data-provider-chip]')
if not chip:
    print('no chip')
    raise SystemExit(1)
data_p=chip.get('data-p')
# find open_mint
open_mint=None
for s in soup.find_all('script'):
    txt=s.get_text()
    if 'window.filmoLibrary' in txt:
        i=txt.find('window.filmoLibrary')
        b=txt.find('{', i)
        depth=0
        for j in range(b, len(txt)):
            if txt[j]=='{': depth+=1
            elif txt[j]=='}': depth-=1
            if depth==0:
                snippet=txt[b:j+1]
                try:
                    obj=json.loads(snippet)
                    open_mint=obj.get('urls',{}).get('openMint')
                except Exception as e:
                    print('json err', e)
                break
        break
print('open_mint', open_mint)
csrf = None
meta = soup.select_one('meta[name=csrf-token]')
if meta:
    csrf = meta.get('content')
    print('csrf', csrf)
headers={'Referer': url}
if csrf:
    headers['X-CSRF-TOKEN'] = csrf
pr=requests.post(open_mint, json={'p': data_p}, headers=headers, cookies=r.cookies, impersonate='chrome120', timeout=10)
print('POST status', pr.status_code)
try:
    print('POST json:', pr.json())
except Exception:
    print('POST text len', len(pr.text))

token = pr.json().get('x')
iframe = open_mint.rstrip('/') + '/' + token
print('iframe', iframe)
r2=requests.get(iframe, impersonate='chrome120', timeout=10, allow_redirects=True)
print('r2.url', r2.url)
text = r2.text
# show a short preview
print('\n--- preview ---')
print(text[:1000])
print('\n--- searching for provider domains ---')
found = set(re.findall(r'https?://[^\"\'\s<>]+', text))
# fallback simpler find
candidates = set()
for w in ['voe.', 'byse', 'vido', 'mixdrop', 'streamtape', 'playmogo', 'veev', 'vidhide', 'vidoza', 'vidmoly']:
    if w in text:
        print('contains', w)

for u in found:
    for w in ['voe.', 'byse', 'vido', 'mixdrop', 'streamtape', 'playmogo']:
        if w in u:
            candidates.add(u)

print('candidates:')
for u in sorted(candidates):
    print(u)

print('\nfull text length', len(text))
