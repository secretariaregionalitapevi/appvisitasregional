from pathlib import Path

p = Path('static/js/music-ministry.js')
s = p.read_text(encoding='utf-8')
s = s.replace("requested:(eventCatalog[0]?.id||'')", "requested:''")
s = s.replace("if(key!=='cargo')query.set(key,value);", 'query.set(key,value);')
s = s.replace('<details class="ministry-exam-session">', '<details class="ministry-exam-session" ${selectedEvent?\'\':\'open\'}>')
s = s.replace('Visão anual de ${data.year}:', 'Integrado anual de ${data.year}:')
s = s.replace('As presenças são somadas entre eventos.', 'Ensaios do ciclo municipal e reuniões gerais da Regional. Percentual sobre encontros conferidos; pendências não contam como ausência.')
s = s.replace('comparar os encontros de 2026.', 'comparar os encontros de ${data.year}.')
p.write_text(s, encoding='utf-8')
p = Path('ColorAdminApp/templates/pages/music_ministry.html')
s = p.read_text(encoding='utf-8').replace("music-ministry.js' %}?v=20261202-8", "music-ministry.js' %}?v=20261203-annual-1")
p.write_text(s, encoding='utf-8')
