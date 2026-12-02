import os,sys,django
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings');django.setup()
from django.test import RequestFactory
from unittest.mock import patch
from ColorAdminApp.modules import music_ministry
from bs4 import BeautifulSoup
r=RequestFactory().get('/musica/acompanhamento/');r.session={'authenticated':True,'user_profile':{'role_id':1,'full_name':'Teste'},'user_id':'test'}
with patch('ColorAdminApp.modules.music_events._allowed',return_value=True):
 response=music_ministry.page(r)
doc=BeautifulSoup(response.content,'html.parser');toolbar=doc.select_one('.ministry-toolbar');print('status',response.status_code,'new',len(toolbar.select('#ministry-new')),'advanced',len(toolbar.select('#ministry-kind')),'actions',len(toolbar.select('.ministry-main-actions')))
