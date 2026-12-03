"""Concilia quatro registros importados, preservando contagens e dados originais."""
import argparse
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from django.conf import settings

from ColorAdminApp.modules.access_control import common_catalog, service_headers
from ColorAdminApp.modules.music_events import _read, _invalidate_annual

EVENT = 'ea4fa72a-1316-4cbe-b384-358f08c1d8e3'
EXPECTED = {
    'DANIELA FRANCA FELIX': ('RECANTO DOS PASSAROS', 'RECANTO', 'BR-21-1481'),
    'FELIPE FIGUEIREDO FELIX': ('RECANTO DOS PASSAROS', 'RECANTO', 'BR-21-1481'),
    'MATEUS DANIEL DA SILVA': ('RECANTO DOS PASSAROS', 'RECANTO', 'BR-21-1481'),
    'ANÍBAL': ('SANTA RITA', 'ITAPEVI', 'BR-22-1980'),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    catalog = {row['comum'].split(' - ')[0]: row for row in common_catalog()}
    original = _read('musica_evento_presencas', evento_id='eq.' + EVENT)
    plan = []
    for name, (old_common, old_city, key) in EXPECTED.items():
        matches = [row for row in original if row['nome'] == name]
        assert len(matches) == 1, (name, len(matches))
        row = matches[0]
        target = catalog[key]
        # O catálogo da importação antiga não contém todas as comuns do SAM.
        # A consulta resolve o código pelo rótulo canônico sem criar FK legada.
        values = {'comum_informada': target['comum'],
                  'municipio_informado': target['cidade']}
        if all(row.get(field) == value for field, value in values.items()):
            continue
        assert (row['comum_informada'], row['municipio_informado']) == (old_common, old_city), name
        plan.append({'before': row, 'values': values})
    print(json.dumps({'aplicar': args.apply, 'registros': len(plan),
                      'destinos': [item['values'] for item in plan]}, ensure_ascii=True))
    if not args.apply or not plan:
        return
    folder = Path('tmp/enr-janeiro-2026')
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(ZoneInfo('America/Sao_Paulo')).strftime('%d_%m_%Y_%H_%M_%S')
    backup = folder / f'antes_correcao_{stamp}.json'
    backup.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')
    for item in plan:
        row = item['before']
        response = requests.patch(
            settings.SUPABASE_URL + '/rest/v1/musica_evento_presencas',
            headers=service_headers('return=representation'),
            params={'id': 'eq.' + row['id'], 'evento_id': 'eq.' + EVENT,
                    'comum_informada': 'eq.' + row['comum_informada'],
                    'municipio_informado': 'eq.' + row['municipio_informado']},
            json=item['values'], timeout=30)
        response.raise_for_status()
        saved = response.json()
        assert len(saved) == 1, row['nome']
        assert all(saved[0][field] == row[field] for field in
                   ('nome', 'categoria', 'cargo', 'situacao', 'instrumento', 'nivel', 'observacoes'))
    after = _read('musica_evento_presencas', evento_id='eq.' + EVENT)
    assert len(after) == len(original)
    for item in plan:
        saved = next(row for row in after if row['id'] == item['before']['id'])
        assert all(saved[field] == value for field, value in item['values'].items())
    _invalidate_annual()
    print(json.dumps({'corrigidos': len(plan), 'backup': str(backup)}, ensure_ascii=True))


if __name__ == '__main__':
    main()
