from pathlib import Path

path = Path('static/js/music-ministry.js')
source = path.read_text(encoding='utf-8')
source = source.replace('>PDF de participação</button>', '><i class="fa fa-file-pdf text-danger me-1" aria-hidden="true"></i>PDF</button>')
source = source.replace('>Excel de participação</button>', '><i class="fa fa-file-excel text-success me-1" aria-hidden="true"></i>Excel</button>')
path.write_text(source, encoding='utf-8')

path = Path('static/css/music-ministry.css')
source = path.read_text(encoding='utf-8')
source += '\n.ministry-annual-actions{display:flex;flex-wrap:wrap;gap:8px;padding:18px 20px 20px}\n'
path.write_text(source, encoding='utf-8')
