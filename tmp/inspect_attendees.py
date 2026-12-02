import os,sys,django
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings');django.setup()
from ColorAdminApp.modules.music_events import _read
from ColorAdminApp.modules.music_events_import import norm
names=['ANDERSON VIANA SILVA','JAIRO RIBEIRO DOS SANTOS','MICHEL FRANK BONFIM CHAVES','RENATO LIMA DOS SANTOS','EDUARDO FRANCISCO DE OLIVEIRA','SINESIO ALEXANDRINA']
rows=_read('musica_evento_presencas',select='id,nome,comum_codigo,comum_informada,municipio_informado,cargo,sam_pessoa_id,local_id,situacao',evento_id='eq.c552a209-3655-4a3f-a30a-dc150994b96e')
print('records',len(rows))
for n in names:
 match=[r for r in rows if norm(n) in norm(r.get('nome')) or norm(r.get('nome')) in norm(n)]
 print(n,match)
for c in ['BR-22-3911','BR-22-4006','BR-22-0421']:
 match=[r for r in rows if c in str(r.get('comum_codigo')) or c in str(r.get('comum_informada'))]
 print(c,len(match),[(r['nome'],r['cargo'],r['sam_pessoa_id']) for r in match])
