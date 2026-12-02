from pathlib import Path
p=Path('static/css/music-ministry.css');s=p.read_text(encoding='utf-8');s+='\n@media(min-width:900px){.ministry-toolbar{grid-template-columns:76px minmax(135px,1fr) minmax(155px,1.15fr) minmax(150px,.85fr) auto;grid-template-areas:"year city common role actions";gap:10px;padding:16px}.ministry-main-actions{gap:5px}.ministry-main-actions .btn{padding-left:9px;padding-right:9px;font-size:11px}}\n';p.write_text(s,encoding='utf-8')
p=Path('static/js/music-ministry.js');s=p.read_text(encoding='utf-8');s=s.replace("const day=v=>String(v||'').slice(0,10).split('-').reverse().join('/');","const day=v=>String(v||'').slice(0,10).split('-').reverse().join('/');\n  const eventLabel=e=>`${String(e.titulo||'').replace(day(e.date),'').replace(/^[\\s·|–—:-]+|[\\s·|–—:-]+$/g,'').trim()} · ${day(e.date)}`;")
s=s.replace('`${event.titulo} · ${day(event.date)}`','eventLabel(event)').replace('`${selected.titulo} · ${day(selected.date)}`','eventLabel(selected)')
p.write_text(s,encoding='utf-8')
p=Path('ColorAdminApp/templates/pages/music_ministry.html');s=p.read_text(encoding='utf-8').replace('20261201-3','20261201-4');p.write_text(s,encoding='utf-8')
