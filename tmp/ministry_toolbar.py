from pathlib import Path
p=Path('ColorAdminApp/templates/pages/music_ministry.html');s=p.read_text(encoding='utf-8')
a=s.index('    <details class="ministry-extra-filters">');b=s.index('    </div></details>',a)+len('    </div></details>')
block=s[a:b];s=s[:a]+s[b:]
needle='Novo encontro</button></div>'
assert needle in s;s=s.replace(needle,'Novo encontro</button>'+block+'</div>',1)
p.write_text(s,encoding='utf-8')
p=Path('static/css/music-ministry.css');s=p.read_text(encoding='utf-8');s+='\n.ministry-toolbar{grid-template-columns:90px minmax(150px,1fr) minmax(180px,1.2fr) minmax(150px,.9fr) auto;grid-template-areas:"year city common role actions";align-items:end}.ministry-main-actions{display:flex;align-items:center;justify-content:flex-end;gap:7px;white-space:nowrap}.ministry-main-actions .btn{white-space:nowrap}.ministry-extra-filters{position:relative;grid-area:auto;align-self:auto}.ministry-extra-filters summary{display:flex;align-items:center;min-height:36px;border:1px solid #d0dce7;border-radius:6px;padding:0 9px;background:#fff;white-space:nowrap}.ministry-extra-grid{position:absolute;z-index:25;right:0;top:calc(100% + 8px);width:min(680px,calc(100vw - 60px));padding:18px;margin:0;border:1px solid #d8e3ec;border-radius:10px;background:#fff;box-shadow:0 16px 36px #173c6230}@media(max-width:1350px){.ministry-toolbar{grid-template-columns:90px 1fr 1fr;grid-template-areas:"year city common" "role actions actions"}}@media(max-width:700px){.ministry-toolbar{grid-template-columns:1fr;grid-template-areas:"year" "city" "common" "role" "actions"}.ministry-main-actions{flex-wrap:wrap;justify-content:flex-start}}\n'
p.write_text(s,encoding='utf-8')
