from pathlib import Path

path = Path('ColorAdminApp/templates/pages/music_exams.html')
source = path.read_text(encoding='utf-8')
source = source.replace('Confirmo que este lote é histórico, sem evento na agenda.',
                        'Autorizo o registro histórico deste lote quando não houver evento na agenda.')
source = source.replace('function importRender(d){importPreview=d;',
                        "function importRender(d){importPreview=d;$('#import-batch-historical').checked=false;")
path.write_bytes(source.encode('utf-8'))
# Verifica o JavaScript real da página, incluindo todos os manipuladores existentes.
inline = source.split('<script>')[-1].split('</script>')[0]
Path('tmp/exam-import-page-check.js').write_bytes(inline.encode('utf-8'))
