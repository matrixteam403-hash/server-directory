from pathlib import Path
import json,re
root=Path(__file__).resolve().parent.parent
text=(root/'source.md').read_text(encoding='utf-8');data=[]
for group,section in enumerate(re.split(r'(?m)^## بخش \d+: ',text)[1:],1):
 parts=re.split(r'(?m)^### (\d+)\. ',section)
 for n,entry in zip(parts[1::2],parts[2::2]):
  title,body=entry.split('\n',1);status='active' if '✅' in title else 'conditional' if '⚠️' in title else 'inactive';name=re.sub(r'[✅⚠️🔴❌~]','',title).strip()
  url=re.search(r'\*\*لینک:\*\*\s*(https?://\S+)',body)
  desc=re.search(r'\*\*توضیحات و منابع:\*\*\s*(.*?)(?=\n\s*\n\*\*محدودیت)',body,re.S)
  limits=re.search(r'\*\*محدودیت ها:\*\*\s*(.*?)(?=\n\s*\n\*\*راه حل)',body,re.S)
  solutions=re.search(r'\*\*راه حل ها:\*\*\s*(.*?)(?=\n\s*---|\Z)',body,re.S)
  def clean(s):return re.sub(r'\*\*|(?<!\w)\*(?!\w)|`|~~','',s or '').strip()
  data.append({'id':int(n),'name':name,'url':url.group(1) if url else '', 'group':group,'status':status,'description':clean(desc.group(1) if desc else ''),'limits':clean(limits.group(1) if limits else ''),'solutions':clean(solutions.group(1) if solutions else '')})
assert len(data)==51 and all(x['description'] and x['limits'] and x['solutions'] for x in data),f'Incomplete extraction: {len(data)}'
(root/'data.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
template=(root/'template.html').read_text(encoding='utf-8')
(root/'index.html').write_text(template.replace('__DATA__',json.dumps(data,ensure_ascii=False).replace('</','<\\/')),encoding='utf-8')
print('Built',len(data),'entries')
