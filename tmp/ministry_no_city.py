from pathlib import Path
p=Path('static/js/music-ministry.js');s=p.read_text(encoding='utf-8').replace("    $('#ministry-cities-panel').hidden=!data.options.cities.length;\n",'');p.write_text(s,encoding='utf-8')
