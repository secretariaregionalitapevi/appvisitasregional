from pathlib import Path

path = Path('ColorAdminApp/templates/pages/music_exams.html')
source = path.read_text(encoding='utf-8')
source = source.replace('>Importar resultados selecionados</button>', '>Importar</button>')
source = source.replace("$('#import-commit').textContent=`Importar ${selected} resultados selecionados`;",
                        "$('#import-commit').textContent='Importar';")
path.write_bytes(source.encode('utf-8'))
Path('tmp/exam-extra-page-check.js').write_bytes(source.split('<script>')[-1].split('</script>')[0].encode('utf-8'))
