from pathlib import Path
p=Path('ColorAdminApp/templates/pages/music_ministry.html');s=p.read_text(encoding='utf-8')
s=s.replace('<button id="ministry-clear" class="btn btn-white border" type="button">Limpar</button></div>', '<button id="ministry-clear" class="btn btn-white border" type="button">Limpar</button><button id="ministry-new" type="button" class="btn btn-primary" {% if not can_manage %}hidden{% endif %}><i class="fa fa-plus me-1"></i>Novo encontro</button></div>')
s=s.replace('    {% if can_manage %}<div class="ministry-actions ministry-manage-actions"><button id="ministry-new" type="button" class="btn btn-primary"><i class="fa fa-plus me-1"></i>Novo encontro / Importar lista</button></div>{% endif %}\n','')
s=s.replace('<section class="events-panel mb-3"><div class="events-heading"><div><h2>Municípios</h2>', '<section id="ministry-cities-panel" class="events-panel mb-3" hidden><div class="events-heading"><div><h2>Municípios</h2>')
p.write_text(s,encoding='utf-8')
p=Path('static/js/music-ministry.js');s=p.read_text(encoding='utf-8');s=s.replace("    $('#ministry-cities').innerHTML=", "    $('#ministry-cities-panel').hidden=!data.options.cities.length;\n    $('#ministry-cities').innerHTML=")
p.write_text(s,encoding='utf-8')
