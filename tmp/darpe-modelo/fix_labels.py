from pathlib import Path
pairs={'Nome do ancião':'Nome do Ancião','Nome do cooperador oficial':'Nome do Cooperador Oficial','Nome do encarregado regional':'Nome do Encarregado Regional','Nome do encarregado local':'Nome do Encarregado Local','WhatsApp do secretário do DARPE':'WhatsApp do Secretário do DARPE'}
p=Path('ColorAdminApp/modules/darpe_inscricoes.py');s=p.read_text(encoding='utf-8')
for a,b in pairs.items(): s=s.replace(a,b)
p.write_text(s,encoding='utf-8')
p=Path('ColorAdminApp/templates/pages/darpe_inscricoes.html');s=p.read_text(encoding='utf-8').replace('darpe-ministry-12','darpe-labels-13');p.write_text(s,encoding='utf-8')
# Stage sibling changes inside the writable workspace before installation.
stage=Path('tmp/darpe-modelo/app-spacing');stage.mkdir(exist_ok=True)
for rel in ['src/domain.js','public/index.html','public/app.js']:
 s=(Path('../APP_FICHA_DARPE')/rel).read_text(encoding='utf-8')
 for a,b in pairs.items(): s=s.replace(a,b)
 s=s.replace('do secretário','do Secretário').replace('ao secretário','ao Secretário').replace('o secretário','o Secretário')
 (stage/Path(rel).name).write_text(s,encoding='utf-8')
