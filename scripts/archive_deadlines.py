#!/usr/bin/env python3
"""Research Navigator: reversible archive of conferences with elapsed submission deadlines.

Designed to run after the existing catalog updater or independently once per day.
Keeps original records unchanged in data/archived_conferences.json.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import os
import sys
from pathlib import Path

TZ = dt.timezone(dt.timedelta(hours=5))  # Asia/Almaty


def parse_day(value):
    """Return ISO calendar day only for an explicit, valid full date."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    try:
        if len(value) == 10 and value[4] == '-' and value[7] == '-':
            return dt.date.fromisoformat(value)
        if len(value) == 10 and value[2] == '.' and value[5] == '.':
            return dt.datetime.strptime(value, '%d.%m.%Y').date()
    except ValueError:
        return None
    return None


def atomic_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(temp, path)


def normalize_archive(raw):
    if isinstance(raw, dict):
        if isinstance(raw.get('conferences'), list):
            return raw
        if isinstance(raw.get('archived_conferences'), list):
            return {'conferences': raw['archived_conferences']}
    return {'conferences': []}


def operate(catalog, archive, today, restore_id=None):
    active = catalog.get('conferences')
    archived = archive.get('conferences')
    if not isinstance(active, list) or not isinstance(archived, list):
        raise ValueError('Ожидается список conferences в обоих файлах')
    active = copy.deepcopy(active)
    archived = copy.deepcopy(archived)
    if restore_id:
        matching = [x for x in archived if str(x.get('id')) == restore_id]
        if len(matching) != 1:
            raise ValueError(f'В архиве нет ровно одной записи id={restore_id!r}')
        if any(str(x.get('id')) == restore_id for x in active):
            raise ValueError('Такая запись уже есть в активном каталоге')
        item = matching[0]
        due = parse_day(item.get('deadline'))
        if due and due < today:
            raise ValueError('Нельзя восстановить запись с прошедшим дедлайном. Сначала уточните дату в архиве.')
        archived = [x for x in archived if str(x.get('id')) != restore_id]
        item.pop('archive_meta', None)
        item.pop('lifecycle_status', None)
        active.append(item)
        return active, archived, {'archived': 0, 'restored': 1, 'skipped_unknown': 0}

    existing_ids = {str(x.get('id')) for x in archived if x.get('id') is not None}
    to_keep = []
    count = 0
    unknown = 0
    for item in active:
        deadline = parse_day(item.get('deadline'))
        if not deadline:
            unknown += 1
            to_keep.append(item)
            continue
        if deadline >= today:
            to_keep.append(item)
            continue
        ident = str(item.get('id'))
        if ident in existing_ids:
            # Do not discard/overwrite any existing archived record on an ID conflict.
            raise ValueError(f'Конфликт ID {ident}: запись есть и в каталоге, и в архиве')
        old = copy.deepcopy(item)
        old['lifecycle_status'] = 'archived_deadline_passed'
        old['archive_meta'] = {
            'reason': 'submission_deadline_passed',
            'deadline_at_archive': item.get('deadline'),
            'archived_on': today.isoformat(),
            'timezone': 'Asia/Almaty',
        }
        archived.append(old)
        existing_ids.add(ident)
        count += 1
    return to_keep, archived, {'archived': count, 'restored': 0, 'skipped_unknown': unknown}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--catalog', default='data/conferences.json')
    parser.add_argument('--archive', default='data/archived_conferences.json')
    parser.add_argument('--today', help='Для тестирования: дата YYYY-MM-DD (по умолчанию Алматы)')
    parser.add_argument('--restore-id', help='Восстановить ID (только если дедлайн еще не прошел)')
    args = parser.parse_args(argv)
    today = dt.date.fromisoformat(args.today) if args.today else dt.datetime.now(TZ).date()
    catalog_path, archive_path = Path(args.catalog), Path(args.archive)
    catalog = json.loads(catalog_path.read_text('utf-8'))
    archive = normalize_archive(json.loads(archive_path.read_text('utf-8'))) if archive_path.exists() else {'conferences': []}
    active, archived, summary = operate(catalog, archive, today, args.restore_id)
    changed = active != catalog['conferences'] or archived != archive['conferences']
    print('Research Navigator archive report ·', today, '(Asia/Almaty)')
    print('Активных:', len(active), '| архивных:', len(archived), '| перенесено:', summary['archived'], '| восстановлено:', summary['restored'])
    print('Без известного дедлайна (не трогаем):', summary['skipped_unknown'])
    if changed:
        catalog['conferences'] = active
        catalog['updated_at'] = dt.datetime.now(TZ).isoformat()
        archive['conferences'] = archived
        archive['updated_at'] = dt.datetime.now(TZ).isoformat()
        archive.setdefault('note', 'Архив публикационных дедлайнов. Не удалять: записи могут быть восстановлены.')
        atomic_json(archive_path, archive)
        atomic_json(catalog_path, catalog)
    else:
        print('Изменений нет')
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f:
            f.write(f'### Архив дедлайнов · {today} (Алматы)\n\n')
            f.write(f"- Перенесено в архив: **{summary['archived']}**\n- Восстановлено: **{summary['restored']}**\n- Активных: **{len(active)}**, архивных: **{len(archived)}**\n- Записей без даты подачи: **{summary['skipped_unknown']}** (сохранены)\n")
    return 0


if __name__ == '__main__':
    sys.exit(main())
