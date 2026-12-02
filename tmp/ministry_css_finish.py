from pathlib import Path
p=Path('static/css/music-ministry.css');s=p.read_text(encoding='utf-8');s+='\n#ministry-metrics:empty,#ministry-scope:empty,#ministry-totals:empty{display:none!important}.ministry-toolbar .ministry-main-actions{grid-area:actions}\n';p.write_text(s,encoding='utf-8')
p=Path('ColorAdminApp/templates/pages/music_ministry.html');s=p.read_text(encoding='utf-8').replace('20261201-2','20261201-3');p.write_text(s,encoding='utf-8')
