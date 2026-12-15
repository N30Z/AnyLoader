from curl_cffi import requests
from bs4 import BeautifulSoup
import json, re
url='https://filmo.to/movies/avatar-aufbruch-nach-pandora'
r=requests.get(url, impersonate='chrome120', timeout=12)
soup=BeautifulSoup(r.text,'html.parser')
chip=soup.select_one('[data-provider-chip]')
if not chip:
    raise SystemExit('no chip')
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
                try:
                    obj=json.loads(txt[b:j+1])
                    open_mint=obj.get('urls',{}).get('openMint')
                except Exception:
                    pass
                break
        break
csrf = None
meta = soup.select_one('meta[name=csrf-token]')
if meta:
    csrf = meta.get('content')
headers={'Referer': url}
if csrf:
    headers['X-CSRF-TOKEN'] = csrf
pr=requests.post(open_mint, json={'p': data_p}, headers=headers, cookies=r.cookies, impersonate='chrome120', timeout=10)
print('post status', pr.status_code)
try:
    print('post json', pr.json())
except Exception:
    print('post text len', len(pr.text))

token = pr.json().get('x')
iframe = open_mint.rstrip('/') + '/' + token
r2=requests.get(iframe, impersonate='chrome120', timeout=15, allow_redirects=True)
print('r2.url', r2.url)
with open('tmp_filmo_iframe.html','w', encoding='utf-8') as fh:
    fh.write(r2.text)
print('wrote tmp_filmo_iframe.html (len', len(r2.text),')')
