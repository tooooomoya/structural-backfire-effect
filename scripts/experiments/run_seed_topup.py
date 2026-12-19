"""Fill the legacy JCSS sample to 50 eligible seed pairs per condition."""
import argparse
import csv
import fcntl
import hashlib
import json
import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree

import yaml

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / 'results_archive_pre_seed150_20261211/summary'
PILOT = ROOT / 'results/seed150-pilot'
RUN = ROOT / 'results/seed-topup'
SUMMARY = RUN / 'summary'
NOTEBOOK = ROOT / 'notebooks/00_build_summary.ipynb'
JUPYTER = ROOT / 'venv/bin/jupyter'
PILOT_IDS = {26, 36}
TARGET = 50
FIRST_NEW = 80
PARALLEL = 18
DIRECTIONS = (1.0, -1.0)


def load_json(path):
    return json.loads(path.read_text())


def write_json(path, value):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, indent=2) + '\n')
    temp.replace(path)


def condition_plan():
    specs = subprocess.check_output([ROOT / 'scripts/experiments/run_all.sh', '--list'], cwd=ROOT, text=True)
    seen = set()
    plan = []
    for row in specs.splitlines():
        condition, spec = row.split('\t')
        topology, mu, epsilon, *params = spec.split()
        network = {key: yaml.safe_load(value)
                   for key, value in (item.split('=', 1) for item in params)}
        config = dict(topology=topology, network_params=network,
                      mu=float(mu), epsilon_s=float(epsilon))
        shape = '_'.join(f'{k}_{v}' for k, v in sorted(network.items()))
        key = hashlib.md5(json.dumps(config, sort_keys=True).encode()).hexdigest()[:8]
        rel = Path(topology) / shape / key
        source = OLD / rel
        if yaml.safe_load((source / 'config.yaml').read_text()) != config:
            raise ValueError(f'Legacy config mismatch for condition {condition}')
        metadata = load_json(source / 'selected_seeds.json')
        seeds = metadata['selected']
        if len(set(seeds)) != len(seeds) or len(seeds) != min(TARGET, metadata['n_valid']):
            raise ValueError(f'Invalid legacy seed counts for condition {condition}')
        if len(seeds) < TARGET and any(not 0 <= seed < FIRST_NEW for seed in seeds):
            raise ValueError(f'Unexpected legacy seed range for condition {condition}')
        seen.add(rel)
        plan.append((int(condition), rel, metadata))
    if len(plan) != 125 or seen != {p.parent.relative_to(OLD) for p in OLD.glob('*/*/*/selected_seeds.json')}:
        raise ValueError('Legacy conditions and current parameter grid do not match')
    if sum(len(meta['selected']) < TARGET for _, _, meta in plan) != 22:
        raise ValueError('The number of legacy conditions below 50 is not 22')
    return plan


def pilot_source(condition, rel):
    fields = (PILOT / 'status' / f'{condition}.tsv').read_text().strip().split('\t')
    source = PILOT / 'summary' / rel
    if fields[:2] != [str(condition), '150'] or Path(fields[4]) != source:
        raise ValueError(f'Unexpected pilot record for condition {condition}')
    return source


def snapshot(raw, step):
    return next(raw.glob(f'GEXF/*/step_{step}.gexf'), None)


def eligible_seed(directory, seed):
    runs = [directory / 'results' / f'run_{seed}_dir_{direction}' for direction in DIRECTIONS]
    has_target = []
    for raw in runs:
        onset = snapshot(raw, 20000)
        if onset is None:
            raise ValueError(f'Missing onset snapshot in {raw}')
        graph = ElementTree.parse(onset)
        ids = {entry.get('id') for entry in graph.findall('.//{*}attributes[@class="node"]/{*}attribute')
               if entry.get('title') == 'target'}
        has_target.append(any(entry.get('for') in ids and entry.get('value', '').lower() == 'true'
                              for entry in graph.findall('.//{*}node/{*}attvalues/{*}attvalue')))
    if not any(has_target):
        return False
    if not all(has_target) or any(snapshot(raw, 40000) is None or not
                                 (raw / 'metrics/result_40000_40000.csv').is_file() for raw in runs):
        raise ValueError(f'Incomplete qualifying seed {seed} in {directory}')
    return True


def compile_model():
    bin_dir = RUN / 'bin'
    bin_dir.mkdir(exist_ok=True)
    classpath = os.pathsep.join(map(str, [*sorted((ROOT / 'lib').rglob('*.jar')), bin_dir]))
    subprocess.run(['javac', '-cp', classpath, '-d', bin_dir, *sorted((ROOT / 'src').glob('*/*.java'))],
                   check=True)
    return classpath


def simulate(directory, classpath, seed, direction):
    key = f'{seed}_{direction}'
    marker = directory / 'done' / key
    if marker.exists():
        return
    raw = directory / 'results' / f'run_{seed}_dir_{direction}'
    if raw.exists():
        shutil.rmtree(raw)
    with (directory / 'logs' / f'{key}.log').open('w') as log:
        subprocess.run(['java', '-Xmx2g', '-XX:+ExitOnOutOfMemoryError', '-cp', classpath,
                        'dynamics.OpinionDynamics', str(seed), str(direction)],
                       cwd=directory, stdout=log, stderr=subprocess.STDOUT, check=True)
    marker.touch()


def simulate_needed(directory, classpath, missing):
    eligible = []
    for first in range(FIRST_NEW, 200, PARALLEL // 2):
        batch = range(first, min(first + PARALLEL // 2, 200))
        with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
            jobs = [pool.submit(simulate, directory, classpath, seed, direction)
                    for seed in batch for direction in DIRECTIONS]
            for job in jobs:
                job.result()
        eligible.extend(seed for seed in batch if eligible_seed(directory, seed))
        print(f'[BATCH] condition={directory.name} seeds={first}–{batch[-1]} '
              f'eligible={len(eligible)} needed={missing}', flush=True)
        if len(eligible) >= missing:
            return batch[-1], eligible
    return 199, eligible


def summarize(directory, rel, missing, eligible):
    notebook = load_json(NOTEBOOK)
    cells = [cell for cell in notebook['cells'] if '# 2. Select up to MAX_SEEDS' in ''.join(cell['source'])]
    if len(cells) != 1:
        raise ValueError('Could not locate Notebook 00 seed selection')
    cell = cells[0]
    source = ''.join(cell['source'])
    start = source.index('rng = np.random.default_rng(RNG_SEED)')
    end = source.index('# ---------------------------------------------------------------------------', start)
    source = source[:start] + (
        f'assert ALL_VALID_SEEDS == {eligible!r}, "Eligibility differs from the simulation runner"\n'
        f'SELECTED_SEEDS = ALL_VALID_SEEDS[:{missing}]\n'
    ) + source[end:]
    cell['source'] = source.splitlines(keepends=True)
    input_nb = directory / '00_build_topup.ipynb'
    write_json(input_nb, notebook)
    staged = directory / 'staged'
    env = dict(os.environ, BACKFIRE_RUNS_DIR=str(directory / 'results'),
               BACKFIRE_RUN_CONFIG=str(directory / 'config.yaml'), BACKFIRE_SUMMARY_DIR=str(staged))
    subprocess.run([JUPYTER, 'nbconvert', '--to', 'notebook', '--execute', '--output-dir',
                    directory, '--output', 'executed.ipynb', '--ExecutePreprocessor.timeout=7200',
                    input_nb], cwd=ROOT, env=env, check=True)
    return staged / rel


def posting_pairs(source):
    with (source / 'post_count_100step.csv').open() as stream:
        return {(int(row['seed']), float(row['target_sign'])) for row in csv.DictReader(stream)}


def verify_pairs(source, seeds):
    expected = {(seed, direction) for seed in seeds for direction in DIRECTIONS}
    if posting_pairs(source) != expected:
        raise ValueError(f'Posting rows do not match the selected seed pairs in {source}')


def merge_csvs(old, new, output, old_seeds, new_seeds):
    tables = sorted(old.glob('*.csv'))
    if {p.name for p in tables} != {p.name for p in new.glob('*.csv')}:
        raise ValueError(f'CSV inventory differs between {old} and {new}')
    verify_pairs(old, old_seeds)
    verify_pairs(new, new_seeds)
    for table in tables:
        with table.open(newline='') as left, (new / table.name).open(newline='') as right, (
            output / table.name
        ).open('w', newline='') as combined:
            old_rows, new_rows = csv.reader(left), csv.reader(right)
            header = next(old_rows)
            if next(new_rows) != header:
                raise ValueError(f'CSV columns differ for {table.name}')
            seed_column = header.index('seed')
            writer = csv.writer(combined, lineterminator='\n')
            writer.writerow(header)
            for rows, seeds in ((old_rows, set(old_seeds)), (new_rows, set(new_seeds))):
                for row in rows:
                    if int(row[seed_column]) not in seeds:
                        raise ValueError(f'Unexpected seed in {table.name}')
                    writer.writerow(row)
    verify_pairs(output, [*old_seeds, *new_seeds])


def top_up(condition, rel, legacy, classpath):
    directory = RUN / 'active' / str(condition)
    for name in ('done', 'logs', 'results'):
        (directory / name).mkdir(parents=True, exist_ok=True)
    old = OLD / rel
    shutil.copyfile(old / 'config.yaml', directory / 'config.yaml')
    seeds = legacy['selected']
    missing = TARGET - len(seeds)
    print(f'[START] condition={condition} legacy={len(seeds)} needed={missing}', flush=True)
    last, eligible = simulate_needed(directory, classpath, missing)
    added = eligible[:missing]
    output = SUMMARY / rel
    output.parent.mkdir(parents=True, exist_ok=True)
    stage = directory / 'merged'
    stage.mkdir(exist_ok=True)
    shutil.copyfile(old / 'config.yaml', stage / 'config.yaml')
    if added:
        new = summarize(directory, rel, missing, eligible)
        merge_csvs(old, new, stage, seeds, added)
    else:
        for table in old.glob('*.csv'):
            shutil.copyfile(table, stage / table.name)
    write_json(stage / 'selected_seeds.json',
               dict(n_valid=legacy['n_valid'] + len(eligible), legacy_n_valid=legacy['n_valid'],
                    selected=sorted(seeds + added),
                    legacy_selected=seeds, additional_selected=added, additional_eligible=eligible,
                    additional_range=[FIRST_NEW, last],
                    rule='Retain legacy seeds and add eligible seed pairs in ascending seed order'))
    stage.rename(output)
    print(f'[COMPLETE] condition={condition} selected={len(seeds) + len(added)} '
          f'raw={last + 1} output={output}', flush=True)
    if len(seeds) + len(added) < TARGET:
        print(f'[SHORTFALL] condition={condition} selected={len(seeds) + len(added)}', flush=True)


def downstream():
    analysis = RUN / 'analysis'
    analysis.mkdir(exist_ok=True)
    (analysis / 'results').mkdir(exist_ok=True)
    for link, target in ((analysis / 'src', ROOT / 'src'), (analysis / 'results/summary', SUMMARY)):
        if not link.is_symlink():
            link.symlink_to(target, target_is_directory=True)
    for source in sorted((ROOT / 'notebooks').glob('0[3-6]_*.ipynb')):
        notebook = analysis / source.name
        if source.name.startswith('06_'):
            # Compare eligibility counts from the original sweep across networks.
            content = load_json(source)
            for cell in content['cells']:
                if cell['cell_type'] == 'code':
                    cell['source'] = [
                        line.replace("sj.get('n_valid')", "sj['legacy_n_valid']")
                        for line in cell['source']
                    ]
            write_json(notebook, content)
        else:
            shutil.copyfile(source, notebook)
        subprocess.run([JUPYTER, 'nbconvert', '--to', 'notebook', '--execute', '--inplace',
                        '--ExecutePreprocessor.timeout=7200', notebook], cwd=analysis, check=True)


def run(plan):
    signature = hashlib.sha256()
    for path in [NOTEBOOK, Path(__file__), *sorted((ROOT / 'src').rglob('*.java')),
                 *sorted((ROOT / 'lib').rglob('*.jar'))]:
        signature.update(str(path.relative_to(ROOT)).encode())
        signature.update(hashlib.sha256(path.read_bytes()).digest())
    provenance = RUN / 'fingerprint.txt'
    current = signature.hexdigest()
    if provenance.exists() and provenance.read_text().strip() != current:
        raise ValueError('Simulation or aggregation inputs changed since this campaign started')
    provenance.write_text(current + '\n')

    pending = []
    for condition, rel, legacy in plan:
        output = SUMMARY / rel
        if output.is_dir():
            continue
        if condition not in PILOT_IDS and len(legacy['selected']) < TARGET:
            pending.append((condition, rel, legacy))
            continue
        source = pilot_source(condition, rel) if condition in PILOT_IDS else OLD / rel
        verify_pairs(source, load_json(source / 'selected_seeds.json')['selected'])
        temporary = output.with_name(output.name + '.copying')
        shutil.copytree(source, temporary, dirs_exist_ok=True)
        metadata = load_json(temporary / 'selected_seeds.json')
        metadata['legacy_n_valid'] = legacy['n_valid']
        write_json(temporary / 'selected_seeds.json', metadata)
        temporary.rename(output)

    if pending:
        classpath = compile_model()
        for condition, rel, legacy in pending:
            top_up(condition, rel, legacy, classpath)
    rows = ['condition\tsource\tlegacy_valid\tn_valid\tselected\tadditional_raw\traw_total\tnote']
    for condition, rel, _ in plan:
        metadata = load_json(SUMMARY / rel / 'selected_seeds.json')
        first, last = metadata.get('additional_range', [0, -1])
        source = 'pilot' if condition in PILOT_IDS else ('topup' if first else 'legacy')
        note = 'shortfall' if len(metadata['selected']) < TARGET else ''
        raw_total = 150 if source == 'pilot' else (last + 1 if source == 'topup' else '')
        rows.append(f"{condition}\t{source}\t{metadata['legacy_n_valid']}\t{metadata['n_valid']}"
                    f"\t{len(metadata['selected'])}\t{last - first + 1}\t{raw_total}\t{note}")
    (RUN / 'conditions.tsv').write_text('\n'.join(rows) + '\n')
    downstream()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Validate the condition plan without starting simulations')
    args = parser.parse_args()
    plan = condition_plan()
    if args.check:
        for condition, rel, metadata in plan:
            if len(metadata['selected']) < TARGET:
                source = 'pilot' if condition in PILOT_IDS else 'topup'
                print(f'{condition}\t{source}\t{len(metadata["selected"])}\t{rel}')
        return
    RUN.mkdir(exist_ok=True)
    with (RUN / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(plan)


if __name__ == '__main__':
    main()
