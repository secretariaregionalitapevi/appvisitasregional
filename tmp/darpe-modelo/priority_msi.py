import ctypes,json,pathlib,shutil
p=pathlib.Path(__file__).parent
msi=ctypes.WinDLL('msi');handle=ctypes.c_uint()
assert msi.MsiOpenDatabaseW(str((p/'converter.msi').resolve()),None,ctypes.byref(handle))==0
def rows(sql,n):
 view=ctypes.c_uint();assert msi.MsiDatabaseOpenViewW(handle,sql,ctypes.byref(view))==0
 assert msi.MsiViewExecute(view,0)==0
 values=[]
 while True:
  record=ctypes.c_uint();code=msi.MsiViewFetch(view,ctypes.byref(record))
  if code==259:break
  assert code==0
  result=[]
  for i in range(1,n+1):
   buf=ctypes.create_unicode_buffer(4096);size=ctypes.c_uint(4096);assert msi.MsiRecordGetStringW(record,i,buf,ctypes.byref(size))==0;result.append(buf.value)
  values.append(result);msi.MsiCloseHandle(record)
 msi.MsiCloseHandle(view);return values
files=rows('SELECT `File`,`Component_`,`FileName` FROM `File`',3)
components=dict(rows('SELECT `Component`,`Directory_` FROM `Component`',2))
dirs={k:(parent,name) for k,parent,name in rows('SELECT `Directory`,`Directory_Parent`,`DefaultDir` FROM `Directory`',3)}
def target(key):
 parent,name=dirs[key];name=name.split(':')[0].split('|')[-1]
 if key=='TARGETDIR':return p/'portable'
 base=target(parent) if parent else p/'portable'
 return base if name=='.' else base/name
flat=p/'flat';missing=[]
for key,component,name in files:
 src=flat/key
 if not src.exists():src=flat/name.split('|')[-1]
 if not src.exists():missing.append(key);continue
 dest=target(components[component])/name.split('|')[-1]
 if not any(part in str(dest).replace('\\','/') for part in ['/program/','/share/registry/','/share/filter/','/share/config/']):continue
 if dest.exists():continue
 dest.parent.mkdir(parents=True,exist_ok=True)
 try:dest.hardlink_to(src)
 except OSError:shutil.copyfile(src,dest)
print('Files arranged',len(files)-len(missing),'missing',len(missing),flush=True)
print(list((p/'portable').rglob('soffice.exe')),flush=True)
