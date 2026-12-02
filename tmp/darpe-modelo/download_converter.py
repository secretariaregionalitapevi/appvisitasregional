import urllib.request,concurrent.futures, pathlib,time
root=pathlib.Path(__file__).parent
url='https://tdf.c3sl.ufpr.br/libreoffice/stable/26.8.3/win/x86_64/LibreOffice_26.8.3_Win_x86-64.msi'
size=376311808; chunk=4*1024*1024
def part(i):
 start=i*chunk;end=min(size-1,start+chunk-1);p=root/f'part-{i:03}'
 if p.exists() and p.stat().st_size==end-start+1:return
 req=urllib.request.Request(url,headers={'Range':f'bytes={start}-{end}'})
 with urllib.request.urlopen(req,timeout=120) as r:
  if r.status!=206:raise RuntimeError('Range unsupported')
  with p.open('wb') as f:
   while data:=r.read(65536):f.write(data)
 if p.stat().st_size!=end-start+1:raise RuntimeError('Incomplete segment')
with concurrent.futures.ThreadPoolExecutor(max_workers=32) as pool:
 for n,_ in enumerate(pool.map(part,range((size+chunk-1)//chunk))):
  if n%16==0:print('Segments verified',n+1,flush=True)
with (root/'converter.msi').open('wb') as dest:
 for i in range((size+chunk-1)//chunk):
  with (root/f'part-{i:03}').open('rb') as src:
   while data:=src.read(1048576):dest.write(data)
print('Converter ready',flush=True)
